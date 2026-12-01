"""Approve-and-send, shared by the web app, Telegram, and the terminal reviewer."""
import asyncio
import html
import logging
import os

from . import mcp_client, reminders
from .mcp_server import send_mailpit_email

logger = logging.getLogger("InvoiceGuardDelivery")

NOTE_TITLES = {
    "Sent": "InvoiceGuard AI Reminder Sent:",
    "Captured": "InvoiceGuard TEST reminder: captured by Mailpit, NOT sent to the customer:",
}


def email_mode(workspace):
    """"real" or "test" for the designated workspace; None where approval only records a decision."""
    if workspace != (os.getenv("INVOICEGUARD_VENDOR_WORKSPACE") or "default"):
        return None
    return "real" if os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD") else "test"


def approve_and_send(engine, workspace, draft_id, *, reviewer, actor, shown):
    """
    Approve a reminder, send it, and record what the mail server reported.

    The approval is committed before sending, so one draft is never sent twice.
    Blocking: call it from a worker thread, not from an event loop.
    Raises ReminderConflict or ReminderNotFound, in which case nothing was sent.
    """
    with engine.begin() as db:
        draft, invoice = reminders.review(
            db, workspace, draft_id, status="Approved", reviewer=reviewer, actor=actor, shown=shown, sending=True,
        )
    try:
        result = send_mailpit_email(
            to_email=draft["delivery"]["recipient"], subject=draft["subject"], body=draft["body"],
        )
    except Exception as error:
        logger.exception("Email dispatch failed for draft %s", draft_id)
        result = {"status": "failed", "error": str(error)}
    with engine.begin() as db:
        draft = reminders.finish_delivery(db, workspace, draft_id, result, actor)

    # The note says whether a real email was sent. Nothing is noted if sending failed or is uncertain.
    note = "skipped"
    if draft["delivery"]["status"] in NOTE_TITLES and invoice["id"].startswith("ODOO-"):
        note = post_note(draft, invoice)
        if note == "failed":
            with engine.begin() as db:
                reminders.add_audit(db, workspace, actor, "Odoo note could not be posted", draft_id, result="Warning")
    return {"draft": draft, "invoice": invoice, "odoo_note": note}


def post_note(draft, invoice):
    title = NOTE_TITLES[draft["delivery"]["status"]]
    text = (
        f"<b>{title}</b><br/>Subject: {html.escape(draft['subject'])}"
        f"<br/><pre>{html.escape(draft['body'])}</pre>"
    )
    try:
        result = asyncio.run(mcp_client.call_tool(
            "post_odoo_note", odoo_invoice_id=int(invoice["id"].removeprefix("ODOO-")), note_text=text,
        ))
        return "posted" if result.get("status") == "success" else "failed"
    except Exception:
        logger.exception("Odoo note failed for draft %s", draft["id"])
        return "failed"
