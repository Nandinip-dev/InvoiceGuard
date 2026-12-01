"""Shared reminder queue: one review and delivery record for the web app and Telegram.

Delivery details are stored inside the draft's JSON data, so no schema change is needed.
"""
import hashlib
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import insert, select, update

from .database import DEFAULT_SETTINGS, audit, drafts, invoices, settings, timestamp, workspaces

REPEAT_AFTER = timedelta(days=7)
EMAIL_STATUS = {"delivered_real_email": "Sent", "delivered": "Captured", "unconfirmed": "Unconfirmed"}
AGENT_FACTS = ("amount", "currency", "dueDate", "reference", "email", "status")


class ReminderNotFound(Exception):
    """No such reminder in this workspace."""


class ReminderConflict(Exception):
    """The reminder cannot be changed in its current state."""


class ReminderChanged(ReminderConflict):
    """The reminder differs from the version the reviewer was shown."""


def amount_label(invoice):
    """The amount with the invoice's own currency. Records without one predate currency support."""
    return f"{invoice.get('currency') or 'USD'} {float(invoice.get('amount', 0.0)):,.2f}"


def lock_workspace(db, workspace):
    db.execute(update(workspaces).where(workspaces.c.id == workspace).values(name=workspaces.c.name))


def add_audit(db, workspace, user, action, resource, result="Success", at=None):
    db.execute(insert(audit).values(workspace=workspace, data={
        "id": str(uuid4()), "timestamp": at or timestamp(), "user": user,
        "action": action, "resource": resource, "result": result,
    }))


def get_invoice(db, workspace, invoice_id):
    return db.scalar(select(invoices.c.data).where(
        invoices.c.workspace == workspace, invoices.c.id == invoice_id,
    ))


def get_draft(db, workspace, draft_id):
    return db.scalar(select(drafts.c.data).where(
        drafts.c.workspace == workspace, drafts.c.id == draft_id,
    ).with_for_update())


def all_drafts(db, workspace):
    return list(db.scalars(select(drafts.c.data).where(drafts.c.workspace == workspace)))


def pending_count(db, workspace):
    return sum(draft["status"] == "Pending" for draft in all_drafts(db, workspace))


def save_draft(db, workspace, draft, *, expected_status):
    result = db.execute(update(drafts).where(
        drafts.c.workspace == workspace, drafts.c.id == draft["id"], drafts.c.status == expected_status,
    ).values(data=draft, status=draft["status"]))
    if result.rowcount != 1:
        raise ReminderConflict("Reminder has already been reviewed")


def revision(draft, recipient):
    """Identify exactly what a reviewer was shown, so a later edit cannot be approved unseen."""
    content = "\0".join((draft["subject"], draft["body"], recipient or ""))
    return hashlib.sha256(content.encode()).hexdigest()[:10]


def outdated(record, invoice):
    """True if a generated draft no longer matches its invoice, or the invoice is not overdue."""
    facts = record.get("invoiceFacts", {})
    generated = record.get("source") in {"ai", "agent"}
    return bool((facts or generated) and (
        invoice is None
        or (generated and invoice["status"] != "Overdue")
        or any(invoice.get(field) != value for field, value in facts.items())
    ))


def check_approval(record, invoice, shown, sending):
    if outdated(record, invoice):
        raise ReminderConflict("Invoice changed after the draft was generated")
    recipient = (invoice or {}).get("email")
    if shown is not None and shown != revision(record, recipient):
        raise ReminderChanged("The draft or recipient changed after it was shown")
    if sending and (invoice is None or invoice["status"] != "Overdue"):
        raise ReminderConflict("The invoice is not overdue")
    if sending and not recipient:
        raise ReminderConflict("The customer has no email address")


def review(db, workspace, draft_id, *, reviewer, actor, status="Pending", edit=None, shown=None, sending=False):
    """Edit, approve, or reject a pending reminder. The only path that changes a review state."""
    lock_workspace(db, workspace)
    record = get_draft(db, workspace, draft_id)
    if record is None:
        raise ReminderNotFound("Reminder not found")
    if record["status"] != "Pending":
        raise ReminderConflict(f"Reminder has already been reviewed ({record['status']})")
    invoice = get_invoice(db, workspace, record["invoiceId"])
    if status == "Approved":
        check_approval(record, invoice, shown, sending)
    now = timestamp()
    if edit is not None:
        changed, action = {**record, **edit}, "Edited reminder draft"
    else:
        changed = {**record, "status": status, "reviewer": reviewer, "reviewedAt": now}
        action = f"{status} reminder"
        if status == "Approved" and sending:
            # Stays "Unconfirmed" if the process stops between approval and the mail server's answer.
            changed["delivery"] = {"status": "Unconfirmed", "recipient": invoice["email"], "sentAt": now}
    save_draft(db, workspace, changed, expected_status="Pending")
    add_audit(db, workspace, actor, action, draft_id, at=now)
    return changed, invoice


def finish_delivery(db, workspace, draft_id, result, actor):
    """Record what the mail server actually reported."""
    lock_workspace(db, workspace)
    record = get_draft(db, workspace, draft_id)
    status = EMAIL_STATUS.get(result.get("status"), "Failed")
    delivery = {**record["delivery"], "status": status, "sentAt": timestamp(), "host": result.get("host", "")}
    if status in {"Failed", "Unconfirmed"}:
        delivery["error"] = str(result.get("error", "Unknown error"))[:300]
    record = {**record, "delivery": delivery}
    save_draft(db, workspace, record, expected_status=record["status"])
    action = {
        "Sent": "Sent reminder email",
        "Captured": "Captured reminder in Mailpit (not sent to customer)",
        "Failed": "Reminder email failed",
        "Unconfirmed": "Reminder email could not be confirmed",
    }[status]
    add_audit(db, workspace, actor, action, draft_id,
              result="Warning" if status in {"Failed", "Unconfirmed"} else "Success")
    return record


def with_revisions(records, stored):
    """Add the revision a reviewer must echo back, so only the version they saw can be sent."""
    recipients = {invoice["id"]: invoice.get("email") for invoice in stored}
    return [{**record, "revision": revision(record, recipients.get(record["invoiceId"]))} for record in records]


def email_records(records):
    return sorted(({
        "id": record["id"], "invoiceId": record["invoiceId"], "subject": record["subject"],
        "body": record["body"], "recipient": record["delivery"]["recipient"],
        "sentAt": record["delivery"]["sentAt"], "status": record["delivery"]["status"],
    } for record in records if record.get("delivery")), key=lambda item: item["sentAt"], reverse=True)


class StaleSync(Exception):
    """A sync that started later has already been stored."""


def sync_invoices(db, workspace, imported, started):
    """Store a complete Odoo fetch. Returns how many stored invoices became unavailable."""
    lock_workspace(db, workspace)
    scope = settings.c.workspace == workspace
    preferences = db.scalar(select(settings.c.data).where(scope))
    if preferences and preferences.get("odooSyncStartedAt", "") >= started:
        raise StaleSync("A newer Odoo sync has already completed")
    existing = {invoice["id"]: invoice for invoice in all_invoices(db, workspace)}
    incoming = {invoice["id"]: invoice for invoice in imported}
    for identifier, invoice in incoming.items():
        if identifier in existing:
            db.execute(update(invoices).where(
                invoices.c.workspace == workspace, invoices.c.id == identifier,
            ).values(data=invoice))
        else:
            db.execute(insert(invoices).values(workspace=workspace, id=identifier, data=invoice))
    unavailable = 0
    for identifier, invoice in existing.items():
        if invoice.get("source") == "odoo" and identifier not in incoming and invoice["status"] != "Unavailable":
            db.execute(update(invoices).where(
                invoices.c.workspace == workspace, invoices.c.id == identifier,
            ).values(data={**invoice, "status": "Unavailable", "daysOverdue": 0}))
            unavailable += 1
    state = {**DEFAULT_SETTINGS, **(preferences or {}), "odooSyncStartedAt": started}
    if preferences is None:
        db.execute(insert(settings).values(workspace=workspace, data=state))
    else:
        db.execute(update(settings).where(scope).values(data=state))
    return unavailable


def all_invoices(db, workspace):
    return list(db.scalars(
        select(invoices.c.data).where(invoices.c.workspace == workspace).order_by(invoices.c.id)
    ))


def pending_draft(db, workspace, invoice_id):
    return next((draft for draft in all_drafts(db, workspace)
                 if draft["invoiceId"] == invoice_id and draft["status"] == "Pending"), None)


def withdraw_outdated(db, workspace):
    """Close pending drafts that can no longer be approved, so a corrected one can replace them."""
    lock_workspace(db, workspace)
    stored = {invoice["id"]: invoice for invoice in all_invoices(db, workspace)}
    count = 0
    for draft in all_drafts(db, workspace):
        if draft["status"] != "Pending" or not outdated(draft, stored.get(draft["invoiceId"])):
            continue
        now = timestamp()
        save_draft(db, workspace, {
            **draft, "status": "Rejected", "reviewer": "InvoiceGuard (invoice changed)",
            "reviewedAt": now, "withdrawn": True,
        }, expected_status="Pending")
        add_audit(db, workspace, "autonomous-agent@invoiceguard.local", "Withdrew outdated reminder draft",
                  draft["id"], at=now)
        count += 1
    return count


def recently_handled(db, workspace, invoice_id):
    """True if this invoice was reviewed recently. A failed send may be drafted again."""
    cutoff = datetime.now(timezone.utc) - REPEAT_AFTER
    return any(
        draft["invoiceId"] == invoice_id and draft["status"] != "Pending" and draft.get("reviewedAt")
        and draft.get("delivery", {}).get("status") != "Failed" and not draft.get("withdrawn")
        and datetime.fromisoformat(draft["reviewedAt"]) > cutoff
        for draft in all_drafts(db, workspace)
    )


def add_agent_draft(db, workspace, invoice, content):
    """Store an agent draft, or return None if another one appeared first."""
    lock_workspace(db, workspace)
    if pending_draft(db, workspace, invoice["id"]):
        return None
    identifier = str(uuid4())
    record = {
        "id": identifier, "invoiceId": invoice["id"], "subject": content["subject"], "body": content["body"],
        "generatedAt": timestamp(), "status": "Pending", "source": "agent",
        "invoiceFacts": {field: invoice.get(field) for field in AGENT_FACTS},
    }
    db.execute(insert(drafts).values(workspace=workspace, id=identifier, status="Pending", data=record))
    add_audit(db, workspace, "autonomous-agent@invoiceguard.local", "Generated reminder draft", invoice["id"])
    return record


def mark_telegram(db, workspace, draft_id, shown):
    """Remember which revision Telegram displayed."""
    lock_workspace(db, workspace)
    record = get_draft(db, workspace, draft_id)
    if record and record["status"] == "Pending":
        save_draft(db, workspace, {**record, "telegramRevision": shown}, expected_status="Pending")
