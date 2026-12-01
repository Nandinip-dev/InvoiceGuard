"""Autonomous AI Agent for InvoiceGuard.

Workflow:
1. Connects to Odoo API (or local data) to fetch overdue invoices.
2. Applies guardrails (anonymizes customer PII, monitors token rate limits).
3. Uses Gemini via FastMCP to generate customized reminder drafts.
4. Stores drafts in the shared review queue and posts them to Telegram for human review.
5. Once approved: dispatches email (real SMTP if configured, otherwise Mailpit) and records the result.
"""
import asyncio
import os
import logging
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv

load_dotenv()

from . import delivery, mcp_client, reminders, vendors
from .database import engine, timestamp
from .telegram_bot import bot_instance

logger = logging.getLogger("InvoiceGuardAgent")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


class AutonomousInvoiceGuardAgent:
    def __init__(self, workspace: Optional[str] = None):
        self.workspace = workspace or os.getenv("INVOICEGUARD_VENDOR_WORKSPACE") or "default"

    def load_overdue(self) -> List[Dict[str, Any]]:
        """Refreshes stored invoices from Odoo when configured, then returns only overdue ones."""
        use_odoo = bool(os.getenv("INVOICEGUARD_ODOO_URL") and os.getenv("INVOICEGUARD_ODOO_API_KEY"))
        if use_odoo:
            started = timestamp()
            imported = vendors.fetch_odoo_invoices()
            try:
                with engine.begin() as db:
                    reminders.sync_invoices(db, self.workspace, imported, started)
            except reminders.StaleSync:
                logger.info("A newer Odoo sync already finished; using its invoices.")
        with engine.begin() as db:
            stored = reminders.all_invoices(db, self.workspace)
        return [
            inv for inv in stored
            if inv["status"] == "Overdue" and (not use_odoo or inv.get("source") == "odoo")
        ]

    def track_scan(self, message: str, result: str) -> None:
        with engine.begin() as db:
            reminders.add_audit(
                db, self.workspace, "autonomous-agent@invoiceguard.local", message, "Overdue scan", result=result,
            )
        logger.log(logging.WARNING if result == "Warning" else logging.INFO, message)

    async def run_cycle(self) -> Dict[str, Any]:
        """Runs one scan. Only overdue invoices are drafted, and every outcome is audited."""
        logger.info("Starting autonomous scan for overdue invoices...")
        try:
            overdue_invoices = self.load_overdue()
            with engine.begin() as db:
                withdrawn = reminders.withdraw_outdated(db, self.workspace)
        except Exception as error:
            logger.exception("Could not load invoices")
            reason = str(error) if isinstance(error, vendors.IntegrationError) else "invoices could not be loaded"
            self.track_scan(f"Scan failed: {reason}. No drafts created.", "Warning")
            return {"overdue_count": 0, "drafts_created": [], "waiting": 0, "handled": 0, "failed": 0,
                    "withdrawn": 0, "error": reason}

        drafts_created: List[Dict[str, Any]] = []
        waiting = handled = failed = 0
        for inv in overdue_invoices:
            try:
                with engine.begin() as db:
                    draft = reminders.pending_draft(db, self.workspace, inv["id"])
                    skip = draft is None and reminders.recently_handled(db, self.workspace, inv["id"])
                if skip:
                    handled += 1
                    continue
                if draft is None:
                    draft = await self.create_draft(inv)
                    if draft is None:
                        waiting += 1
                        continue
                    drafts_created.append({"invoice": inv, "draft": draft})
                else:
                    waiting += 1
            except Exception:
                # One bad invoice must not stop the others.
                logger.exception("Could not prepare a draft for %s", inv["id"])
                failed += 1
                continue

            # Ask for review once per revision, including drafts created in the web app.
            try:
                if draft.get("telegramRevision") != reminders.revision(draft, inv.get("email")):
                    await self.show_in_telegram(draft["id"])
            except Exception:
                logger.exception("Could not show draft %s in Telegram; it will be retried", draft["id"])

        if overdue_invoices:
            summary = (
                f"Scan found {len(overdue_invoices)} overdue: {len(drafts_created)} drafted, "
                f"{waiting} already pending, {handled} recently reviewed, {failed} failed"
            )
        else:
            summary = "Scan found no overdue invoices. No drafts created."
        if withdrawn:
            summary += f" ({withdrawn} outdated withdrawn)"
        self.track_scan(summary, "Warning" if failed else "Success")
        return {
            "overdue_count": len(overdue_invoices), "drafts_created": drafts_created,
            "waiting": waiting, "handled": handled, "failed": failed,
            "withdrawn": withdrawn, "error": None,
        }

    async def create_draft(self, inv: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Writes one draft. Returns None if another one appeared meanwhile."""
        content = await mcp_client.call_tool(
            "generate_reminder_draft",
            invoice_reference=inv.get("reference") or inv["id"],
            customer_name=inv.get("customer", "Client"),
            customer_email=inv.get("email") or "",
            due_date=inv.get("dueDate", "recent"),
            amount_due=float(inv.get("amount", 0.0)),
            currency=inv.get("currency") or "USD",
        )
        with engine.begin() as db:
            return reminders.add_agent_draft(db, self.workspace, inv, content)

    async def show_in_telegram(self, draft_id: str) -> bool:
        """Posts the current version of a pending draft for review."""
        with engine.begin() as db:
            draft = reminders.get_draft(db, self.workspace, draft_id)
            invoice = reminders.get_invoice(db, self.workspace, draft["invoiceId"]) if draft else None
        if not draft or not invoice or draft["status"] != "Pending":
            return False
        if not await bot_instance.send_draft_for_approval(draft_id, invoice, draft):
            return False
        with engine.begin() as db:
            reminders.mark_telegram(db, self.workspace, draft_id, reminders.revision(draft, invoice.get("email")))
        return True

    def reject(self, draft_id: str, reviewer: str) -> Dict[str, Any]:
        with engine.begin() as db:
            return reminders.review(
                db, self.workspace, draft_id, status="Rejected", reviewer=reviewer, actor="telegram-approver",
            )[0]

    async def approve_and_send(self, draft_id: str, reviewer: str, shown: str) -> Dict[str, Any]:
        """Approves and sends one draft. See delivery.approve_and_send."""
        return await asyncio.to_thread(
            delivery.approve_and_send, engine, self.workspace, draft_id,
            reviewer=reviewer, actor="telegram-approver", shown=shown,
        )


if __name__ == "__main__":
    agent = AutonomousInvoiceGuardAgent()
    asyncio.run(agent.run_cycle())
