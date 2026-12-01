"""Telegram Bot for Human-in-the-Loop approval of payment reminder drafts.

Features:
- Pushes reminder drafts to an authorized Telegram chat with inline [Approve] and [Reject] buttons.
- Accepts reviews only from the authorized chat.
- On Approve: approves the shared draft, sends the email, and reports the actual result.
- On Reject: marks the shared draft rejected and logs an audit record.
"""
import os
import logging
from typing import Dict, Any, Optional
from dotenv import load_dotenv

load_dotenv()

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from . import reminders
from .database import engine
from .log_safety import protect_logs
from .mcp_server import email_destination

logger = logging.getLogger("InvoiceGuardTelegram")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
protect_logs()


class TelegramApprovalBot:
    def __init__(self, token: Optional[str] = None, authorized_chat_id: Optional[str] = None):
        self.token = os.getenv("TELEGRAM_BOT_TOKEN") if token is None else token
        self.authorized_chat_id = os.getenv("TELEGRAM_CHAT_ID") if authorized_chat_id is None else authorized_chat_id
        self.app: Optional[Application] = None
        if self.token:
            self.app = Application.builder().token(self.token).build()
            self._setup_handlers()

    def _setup_handlers(self):
        if not self.app:
            return
        self.app.add_handler(CommandHandler("start", self._cmd_start))
        self.app.add_handler(CommandHandler("status", self._cmd_status))
        self.app.add_handler(CallbackQueryHandler(self._handle_callback))

    def _authorized(self, chat_id) -> bool:
        return bool(self.authorized_chat_id) and str(chat_id) == str(self.authorized_chat_id)

    async def _cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = str(update.effective_chat.id)
        user_name = update.effective_user.first_name if update.effective_user else "User"
        msg = (
            f"👋 Welcome {user_name} to InvoiceGuard Autonomous Agent Bot!\n\n"
            f"Your Chat ID is: {chat_id}\n\n"
            f"Whenever the autonomous agent detects overdue invoices, "
            f"draft reminders will be sent to the authorized chat for review and approval."
        )
        await update.message.reply_text(msg)

    async def _cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._authorized(update.effective_chat.id):
            return
        workspace = os.getenv("INVOICEGUARD_VENDOR_WORKSPACE") or "default"
        with engine.begin() as db:
            count = reminders.pending_count(db, workspace)
        await update.message.reply_text(f"📋 Currently {count} reminder draft(s) awaiting approval.")

    def format_draft_message(self, draft_id: str, invoice: Dict[str, Any], draft: Dict[str, Any]) -> str:
        # Plain text: Markdown characters in customer data must not break the message.
        ref = invoice.get("reference") or invoice.get("id")
        days = invoice.get("daysOverdue", 0)
        timing = f"{days} days overdue" if days else "not yet overdue"
        return (
            f"🚨 Payment Reminder Draft\n\n"
            f"📄 Invoice Reference: {ref}\n"
            f"🏢 Customer: {invoice.get('customer', 'Client')}\n"
            f"💰 Amount Due: {reminders.amount_label(invoice)}\n"
            f"📅 Due Date: {invoice.get('dueDate', 'N/A')} ({timing})\n"
            f"📬 To: {invoice.get('email') or 'NO EMAIL ADDRESS'}\n"
            f"🚚 Delivery: {email_destination()}\n\n"
            f"✉️ Subject: {draft.get('subject', '')}\n\n"
            f"{draft.get('body', '').strip()}\n\n"
            f"Select an action below:"
        )

    async def send_draft_for_approval(self, draft_id: str, invoice: Dict[str, Any], draft: Dict[str, Any]) -> bool:
        """Sends an interactive draft card. Returns True only if Telegram accepted it."""
        if not (self.app and self.authorized_chat_id):
            logger.info("Telegram is not configured. Draft %s is waiting in the web app.", draft_id)
            return False

        shown = reminders.revision(draft, invoice.get("email"))
        reply_markup = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Approve & Send", callback_data=f"approve:{draft_id}:{shown}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"reject:{draft_id}:{shown}"),
        ]])
        try:
            await self.app.bot.send_message(
                chat_id=self.authorized_chat_id,
                text=self.format_draft_message(draft_id, invoice, draft),
                reply_markup=reply_markup,
            )
            logger.info("Draft %s sent to Telegram", draft_id)
            return True
        except Exception as e:
            logger.error(f"Failed to send draft to Telegram: {e}")
            return False

    @staticmethod
    def format_result(result: Dict[str, Any], reviewer: str) -> str:
        """Reports the recorded delivery result, never an assumed one."""
        delivery = result["draft"]["delivery"]
        ref = result["invoice"].get("reference") or result["invoice"]["id"]
        recipient = delivery["recipient"]
        outcome = {
            "Sent": f"📧 Real email accepted by {delivery.get('host')} for {recipient}.",
            "Captured": f"🧪 Captured by the Mailpit test server. {recipient} did NOT receive it.",
            "Unconfirmed": (
                f"⚠️ Email may or may NOT have been sent: {delivery.get('error')}\n"
                f"Check the mailbox. It will not be drafted again for 7 days."
            ),
            "Failed": f"⚠️ Email NOT confirmed as sent: {delivery.get('error')}\nA new draft will be prepared at the next scan.",
        }[delivery["status"]]
        note = {
            "posted": "Odoo note posted.",
            "failed": "⚠️ Odoo note could not be posted.",
            "skipped": "No Odoo note posted.",
        }[result["odoo_note"]]
        return f"✅ Approved by {reviewer}\n\nInvoice: {ref}\n{outcome}\n{note}"

    async def _handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()

        if not query.message or not self._authorized(query.message.chat.id):
            logger.warning("Ignored a Telegram review from an unauthorized chat.")
            return

        parts = (query.data or "").split(":")
        if len(parts) != 3 or parts[0] not in {"approve", "reject"}:
            await query.edit_message_text("⚠️ This card is out of date. Review the draft in InvoiceGuard.")
            return
        action, draft_id, shown = parts

        from .agent import AutonomousInvoiceGuardAgent
        agent = AutonomousInvoiceGuardAgent()
        reviewer = f"{query.from_user.first_name} (Telegram)"
        try:
            if action == "approve":
                result = await agent.approve_and_send(draft_id, reviewer, shown)
                text = self.format_result(result, reviewer)
            else:
                agent.reject(draft_id, reviewer)
                text = f"❌ Rejected by {reviewer}. Nothing was sent."
        except (reminders.ReminderConflict, reminders.ReminderNotFound) as error:
            text = f"⚠️ {error}. Nothing was sent by this action."
            if isinstance(error, reminders.ReminderChanged):
                await agent.show_in_telegram(draft_id)
        logger.info("Handled Telegram %s for draft %s", action, draft_id)
        await query.edit_message_text(text)

    def run_polling(self):
        """Starts the bot in polling mode (blocking)."""
        if self.app:
            logger.info("Starting Telegram Bot Polling...")
            self.app.run_polling()
        else:
            logger.warning("TELEGRAM_BOT_TOKEN not provided, bot polling skipped.")


# Global instance
bot_instance = TelegramApprovalBot()
