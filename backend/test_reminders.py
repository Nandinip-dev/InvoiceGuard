import os
import smtplib
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import create_engine, insert

from . import agent as agent_module
from . import delivery, mcp_client, mcp_server, reminders, sync_odoo, telegram_bot, vendors
from .database import audit, drafts, invoices, metadata, workspaces

INVOICE = {
    "id": "ODOO-17", "reference": "INV/17", "customer": "A_B *Co*", "email": "billing@example.test",
    "initials": "AB", "tone": "blue", "invoiceDate": "2026-10-01", "dueDate": "2026-10-31",
    "amount": 15.25, "daysOverdue": 30, "status": "Overdue", "source": "odoo",
}
CONTENT = {"subject": "Reminder", "body": "Please <pay> INV/17."}


class SharedReminderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # A separate engine: these tests must never reach the configured database or mail server.
        self.engine = create_engine(f"sqlite:///{directory.name}/test.db")
        self.addCleanup(self.engine.dispose)
        metadata.create_all(self.engine)
        with self.engine.begin() as db:
            db.execute(insert(workspaces).values(id="finance", name="Finance"))
        self.send = MagicMock(return_value={"status": "delivered_real_email", "host": "smtp.test:587"})
        self.note = MagicMock(return_value={"status": "success"})
        self.bot = MagicMock()
        self.bot.send_draft_for_approval = AsyncMock(return_value=True)
        self.generate = MagicMock(return_value=CONTENT)
        self.fetch = MagicMock(return_value=[INVOICE])
        for patcher in (
            patch.object(agent_module, "engine", self.engine),
            patch.object(telegram_bot, "engine", self.engine),
            patch.object(delivery, "send_mailpit_email", self.send),
            patch.object(agent_module, "bot_instance", self.bot),
            patch.object(mcp_client, "call_tool", self.call_tool),
            patch.object(vendors, "fetch_odoo_invoices", self.fetch),
            patch.dict(os.environ, {
                "INVOICEGUARD_VENDOR_WORKSPACE": "finance",
                "INVOICEGUARD_ODOO_URL": "https://odoo.example.test", "INVOICEGUARD_ODOO_API_KEY": "mock",
            }),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.agent = agent_module.AutonomousInvoiceGuardAgent()

    async def call_tool(self, name, **arguments):
        return {"generate_reminder_draft": self.generate, "post_odoo_note": self.note}[name](**arguments)

    async def new_draft(self):
        return (await self.agent.run_cycle())["drafts_created"][0]["draft"]

    def shown(self, draft):
        return reminders.revision(draft, INVOICE["email"])

    async def approve(self, draft):
        return await self.agent.approve_and_send(draft["id"], "Rae", self.shown(draft))

    def emails(self):
        with self.engine.begin() as db:
            return reminders.email_records(reminders.all_drafts(db, "finance"))

    async def test_send_results_are_recorded_truthfully(self):
        for result, status, noted in (
            ({"status": "delivered_real_email", "host": "h"}, "Sent", True),
            ({"status": "delivered", "host": "h"}, "Captured", True),
            ({"status": "failed_real_smtp", "error": "refused"}, "Failed", False),
            ({"status": "failed", "error": "offline"}, "Failed", False),
            ({"status": "unconfirmed", "error": "dropped"}, "Unconfirmed", False),
        ):
            with self.subTest(result=result["status"]):
                with self.engine.begin() as db:
                    db.execute(drafts.delete())
                self.note.reset_mock()
                self.send.return_value = result
                outcome = await self.approve(await self.new_draft())
                self.assertEqual([email["status"] for email in self.emails()], [status])
                self.assertEqual(self.note.called, noted)
                if noted:
                    note = self.note.call_args.kwargs["note_text"]
                    self.assertEqual("Reminder Sent" in note, status == "Sent")
                    self.assertEqual("NOT sent to the customer" in note, status == "Captured")
                text = telegram_bot.TelegramApprovalBot.format_result(outcome, "Rae")
                self.assertEqual("Real email accepted" in text, status == "Sent")
                self.assertEqual("NOT" in text, status != "Sent")

    async def test_note_escapes_html_and_note_failure_is_reported(self):
        self.note.return_value = {"status": "simulated_fallback"}
        outcome = await self.approve(await self.new_draft())
        self.assertIn("&lt;pay&gt;", self.note.call_args.kwargs["note_text"])
        self.assertEqual(outcome["odoo_note"], "failed")

    async def test_raised_send_error_is_a_failure(self):
        self.send.side_effect = ValueError("bad header")
        await self.approve(await self.new_draft())
        self.assertEqual(self.emails()[0]["status"], "Failed")

    async def test_second_approval_does_not_send_again(self):
        draft = await self.new_draft()
        await self.approve(draft)
        with self.assertRaises(reminders.ReminderConflict):
            await self.approve(draft)
        self.send.assert_called_once()

    async def test_web_decision_blocks_telegram_and_sends_nothing(self):
        draft = await self.new_draft()
        with self.engine.begin() as db:
            reminders.review(db, "finance", draft["id"], status="Approved", reviewer="Web", actor="web")
        with self.assertRaises(reminders.ReminderConflict):
            await self.approve(draft)
        self.send.assert_not_called()
        self.assertEqual(self.emails(), [])

    async def test_telegram_decision_blocks_web(self):
        draft = await self.new_draft()
        self.agent.reject(draft["id"], "Rae")
        with self.engine.begin() as db, self.assertRaises(reminders.ReminderConflict):
            reminders.review(db, "finance", draft["id"], status="Approved", reviewer="Web", actor="web")

    async def test_edit_after_card_blocks_send(self):
        draft = await self.new_draft()
        with self.engine.begin() as db:
            reminders.review(db, "finance", draft["id"], reviewer="Web", actor="web", edit={"body": "New"})
        with self.assertRaises(reminders.ReminderChanged):
            await self.approve(draft)
        self.send.assert_not_called()

    async def test_invoice_change_blocks_send(self):
        draft = await self.new_draft()
        for change in ({"amount": 1}, {"email": "other@example.test"}, {"status": "Paid"}):
            with self.subTest(change=change):
                with self.engine.begin() as db:
                    db.execute(invoices.update().values(data={**INVOICE, **change}))
                with self.assertRaises(reminders.ReminderConflict):
                    await self.approve(draft)
        self.send.assert_not_called()

    async def test_missing_email_blocks_send(self):
        self.fetch.return_value = [{**INVOICE, "email": ""}]
        draft = await self.new_draft()
        with self.assertRaises(reminders.ReminderConflict):
            await self.agent.approve_and_send(draft["id"], "Rae", reminders.revision(draft, ""))
        self.send.assert_not_called()

    async def test_scans_do_not_repeat_drafts_or_cards(self):
        draft = await self.new_draft()
        await self.agent.run_cycle()
        self.bot.send_draft_for_approval.assert_awaited_once()
        await self.approve(draft)
        self.assertEqual((await self.agent.run_cycle())["drafts_created"], [])
        self.generate.assert_called_once()

    async def test_failed_send_is_drafted_again(self):
        self.send.return_value = {"status": "failed", "error": "offline"}
        await self.approve(await self.new_draft())
        self.assertEqual(len((await self.agent.run_cycle())["drafts_created"]), 1)

    async def test_unconfirmed_send_is_not_drafted_again(self):
        self.send.return_value = {"status": "unconfirmed", "error": "dropped"}
        await self.approve(await self.new_draft())
        self.assertEqual((await self.agent.run_cycle())["drafts_created"], [])

    def test_mail_server_results_are_classified(self):
        for error, refused, quit_error, expected in (
            (None, {}, None, "delivered"),
            (None, {}, smtplib.SMTPResponseException(421, b"busy"), "delivered"),
            (None, {"bad@example.test": (550, b"no")}, None, "unconfirmed"),
            (smtplib.SMTPServerDisconnected("dropped"), {}, None, "unconfirmed"),
            (TimeoutError("slow"), {}, None, "unconfirmed"),
            (smtplib.SMTPRecipientsRefused({}), {}, None, "failed"),
            (smtplib.SMTPDataError(554, b"spam"), {}, None, "failed"),
        ):
            for real in (False, True):
                credentials = {"SMTP_USER": "u", "SMTP_PASSWORD": "p"} if real else {"SMTP_USER": "", "SMTP_PASSWORD": ""}
                with self.subTest(error=error, real=real), patch.dict(os.environ, credentials), \
                        patch.object(mcp_server.smtplib, "SMTP") as smtp:
                    smtp.return_value.send_message.side_effect = error
                    smtp.return_value.send_message.return_value = refused
                    smtp.return_value.quit.side_effect = quit_error
                    status = mcp_server.send_mailpit_email("a@example.test", "s", "b")["status"]
                    wanted = {"delivered": "delivered_real_email", "failed": "failed_real_smtp"}.get(expected, expected)
                    self.assertEqual(status, wanted if real else expected)

    async def test_undelivered_card_is_retried(self):
        self.bot.send_draft_for_approval.return_value = False
        await self.new_draft()
        await self.agent.run_cycle()
        self.assertEqual(self.bot.send_draft_for_approval.await_count, 2)

    def scans(self):
        with self.engine.begin() as db:
            return [(row["action"], row["result"]) for row in db.scalars(
                audit.select().with_only_columns(audit.c.data).order_by(audit.c.sequence)
            ) if row["resource"] == "Overdue scan"]

    async def test_nothing_overdue_creates_nothing_and_is_tracked(self):
        self.fetch.return_value = [
            {**INVOICE, "id": f"ODOO-{n}", "status": status}
            for n, status in enumerate(("Due soon", "Paid", "Unavailable"), 1)
        ]
        result = await self.agent.run_cycle()
        self.assertEqual((result["overdue_count"], result["drafts_created"]), (0, []))
        self.generate.assert_not_called()
        self.bot.send_draft_for_approval.assert_not_awaited()
        with self.engine.begin() as db:
            self.assertEqual(reminders.all_drafts(db, "finance"), [])
            self.assertEqual(len(reminders.all_invoices(db, "finance")), 3)
        self.assertEqual(self.scans(), [("Scan found no overdue invoices. No drafts created.", "Success")])

    async def test_only_overdue_invoices_are_drafted(self):
        self.fetch.return_value = [INVOICE, {**INVOICE, "id": "ODOO-18", "status": "Due soon"}]
        result = await self.agent.run_cycle()
        self.assertEqual([item["draft"]["invoiceId"] for item in result["drafts_created"]], ["ODOO-17"])

    def test_overdue_tool_has_no_fallback_and_does_not_hide_failures(self):
        self.fetch.return_value = [{**INVOICE, "status": "Due soon"}]
        self.assertEqual(mcp_server.get_overdue_invoices(), [])
        self.fetch.side_effect = vendors.IntegrationError("Odoo sync failed")
        with self.assertRaises(vendors.IntegrationError):
            mcp_server.get_overdue_invoices()

    async def test_failed_sync_creates_nothing_and_is_tracked(self):
        with self.engine.begin() as db:
            db.execute(insert(invoices).values(workspace="finance", id=INVOICE["id"], data=INVOICE))
        self.fetch.side_effect = vendors.IntegrationError("Odoo sync failed")
        result = await self.agent.run_cycle()
        self.assertEqual(result["drafts_created"], [])
        self.assertEqual(result["error"], "Odoo sync failed")
        self.generate.assert_not_called()
        self.assertEqual(self.scans(), [("Scan failed: Odoo sync failed. No drafts created.", "Warning")])

    async def test_scan_tracks_payment_and_blocks_the_old_draft(self):
        draft = await self.new_draft()
        self.fetch.return_value = [{**INVOICE, "status": "Paid"}]
        await self.agent.run_cycle()
        with self.assertRaises(reminders.ReminderConflict):
            await self.approve(draft)
        self.send.assert_not_called()

    async def test_changed_balance_replaces_the_draft(self):
        old = await self.new_draft()
        self.fetch.return_value = [{**INVOICE, "amount": 5}]
        result = await self.agent.run_cycle()
        self.assertEqual((result["withdrawn"], len(result["drafts_created"])), (1, 1))
        new = result["drafts_created"][0]["draft"]
        with self.assertRaises(reminders.ReminderConflict):
            await self.approve(old)
        self.send.assert_not_called()
        await self.approve(new)
        self.send.assert_called_once()

    async def test_paid_invoice_leaves_nothing_pending(self):
        await self.new_draft()
        self.fetch.return_value = [{**INVOICE, "status": "Paid"}]
        await self.agent.run_cycle()
        with self.engine.begin() as db:
            self.assertEqual(reminders.pending_count(db, "finance"), 0)
        self.assertEqual(
            self.scans()[-1][0], "Scan found no overdue invoices. No drafts created. (1 outdated withdrawn)",
        )

    async def test_failed_sync_withdraws_nothing(self):
        await self.new_draft()
        self.fetch.side_effect = vendors.IntegrationError("Odoo sync failed")
        await self.agent.run_cycle()
        with self.engine.begin() as db:
            self.assertEqual(reminders.pending_count(db, "finance"), 1)

    async def test_human_rejection_is_not_redrafted(self):
        draft = await self.new_draft()
        self.agent.reject(draft["id"], "Rae")
        self.assertEqual((await self.agent.run_cycle())["drafts_created"], [])

    def test_sync_command_leaves_other_workspaces_alone(self):
        with self.engine.begin() as db:
            db.execute(insert(workspaces).values(id="other", name="Other"))
            for identifier in (INVOICE["id"], "ODOO-99"):
                db.execute(insert(invoices).values(workspace="other", id=identifier, data={**INVOICE, "id": identifier}))
            db.execute(insert(invoices).values(workspace="finance", id="ODOO-99", data={**INVOICE, "id": "ODOO-99"}))
            before = reminders.all_invoices(db, "other")
        with patch.object(sync_odoo, "engine", self.engine), patch("builtins.print"):
            sync_odoo.test_odoo()
        with self.engine.begin() as db:
            self.assertEqual(reminders.all_invoices(db, "other"), before)
            self.assertEqual(
                {inv["id"]: inv["status"] for inv in reminders.all_invoices(db, "finance")},
                {"ODOO-17": "Overdue", "ODOO-99": "Unavailable"},
            )

    async def test_drafts_and_cards_use_the_invoice_currency(self):
        invoice = {**INVOICE, "amount": 50000.0, "currency": "INR"}
        self.fetch.return_value = [invoice]
        await self.agent.run_cycle()
        self.assertEqual(self.generate.call_args.kwargs["currency"], "INR")
        card = telegram_bot.TelegramApprovalBot(token="", authorized_chat_id="1").format_draft_message(
            "d", invoice, CONTENT,
        )
        self.assertIn("INR 50,000.00", card)
        self.assertNotIn("USD", card)

    async def test_currency_change_replaces_the_draft(self):
        self.fetch.return_value = [{**INVOICE, "currency": "USD"}]
        old = await self.new_draft()
        self.fetch.return_value = [{**INVOICE, "currency": "INR"}]
        result = await self.agent.run_cycle()
        self.assertEqual((result["withdrawn"], len(result["drafts_created"])), (1, 1))
        with self.assertRaises(reminders.ReminderConflict):
            await self.approve(old)

    def test_ai_text_with_the_wrong_amount_or_currency_is_replaced(self):
        for text, provider in (
            ("Dear Valued Customer, please pay INR 50,000.00 soon.\n\nBest regards,\nFinance Team", "gemini"),
            ("Dear Valued Customer, please pay USD 50,000.00 soon.\n\nBest regards,\nFinance Team", "fallback"),
            ("Dear Valued Customer, please pay INR 5,000.00 soon.\n\nBest regards,\nFinance Team", "fallback"),
        ):
            with self.subTest(text=text), patch.dict(os.environ, {"GEMINI_API_KEY": "mock"}), \
                    patch.object(mcp_server.genai, "Client") as client:
                client.return_value.models.generate_content.return_value.text = text
                client.return_value.models.generate_content.return_value.usage_metadata = None
                draft = mcp_server.generate_reminder_draft(
                    "INV/1", "Acme", "a@example.test", "2026-10-31", 50000.0, currency="INR",
                )
                self.assertTrue(draft["provider"].startswith(provider))
                self.assertIn("INR 50,000.00", draft["body"])
                self.assertNotIn("USD", draft["body"])

    def test_ai_wording_is_ready_to_send(self):
        body = "Dear Valued Customer, please pay INR 100.00 for INV/[10]."
        end = "\n\nBest regards,\nFinance Team"
        for text, provider in (
            (body + end, "gemini"),
            ("Subject: Friendly reminder\n\n" + body + end, "gemini"),
            (body + "\n\nBest regards,\n\n[Your Name/Company Name]", "fallback"),
            (body + " Contact [Phone]." + end, "fallback"),
            (body + " Call <Phone Number>." + end, "fallback"),
            (body + " From {{company}}." + end, "fallback"),
            (body + " Signed, Your Name." + end, "fallback"),
            (body + " This was cut sho", "fallback"),
            (body + end + "\nP.S. extra", "fallback"),
        ):
            with self.subTest(text=text), patch.dict(os.environ, {"GEMINI_API_KEY": "mock"}), \
                    patch.object(mcp_server.genai, "Client") as client:
                client.return_value.models.generate_content.return_value.text = text
                client.return_value.models.generate_content.return_value.usage_metadata = None
                draft = mcp_server.generate_reminder_draft(
                    "INV/[10]", "Acme [India]", "a@example.test", "2026-10-31", 100.0, currency="INR",
                )
                self.assertTrue(draft["provider"].startswith(provider), draft["provider"])
                self.assertTrue(draft["body"].startswith("Dear Acme [India],"))
                self.assertTrue(draft["body"].endswith("Finance Team"))
                self.assertNotIn("Subject:", draft["body"])
                self.assertNotIn("Your Name", draft["body"])

    async def test_scan_marks_missing_invoice_unavailable(self):
        await self.new_draft()
        self.fetch.return_value = []
        await self.agent.run_cycle()
        with self.engine.begin() as db:
            self.assertEqual(reminders.all_invoices(db, "finance")[0]["status"], "Unavailable")

    async def test_existing_due_soon_draft_cannot_be_approved_or_sent(self):
        invoice = {**INVOICE, "status": "Due soon"}
        with self.engine.begin() as db:
            db.execute(insert(invoices).values(workspace="finance", id=invoice["id"], data=invoice))
            draft = reminders.add_agent_draft(db, "finance", invoice, CONTENT)
        with self.assertRaises(reminders.ReminderConflict):
            await self.approve(draft)
        self.send.assert_not_called()

    async def test_scan_counts_are_tracked(self):
        self.fetch.return_value = [INVOICE, {**INVOICE, "id": "ODOO-18"}]
        self.generate.side_effect = [CONTENT, ValueError("blocked")]
        result = await self.agent.run_cycle()
        self.assertEqual((len(result["drafts_created"]), result["failed"]), (1, 1))
        self.generate.side_effect = None
        await self.agent.run_cycle()
        draft = result["drafts_created"][0]["draft"]
        await self.approve(draft)
        await self.agent.run_cycle()
        self.assertEqual(self.scans(), [
            ("Scan found 2 overdue: 1 drafted, 0 already pending, 0 recently reviewed, 1 failed", "Warning"),
            ("Scan found 2 overdue: 1 drafted, 1 already pending, 0 recently reviewed, 0 failed", "Success"),
            ("Scan found 2 overdue: 0 drafted, 1 already pending, 1 recently reviewed, 0 failed", "Success"),
        ])

    async def test_local_scan_without_odoo_uses_only_this_workspace(self):
        with self.engine.begin() as db:
            db.execute(insert(workspaces).values(id="other", name="Other"))
            for workspace, identifier in (("finance", "LOCAL-1"), ("other", "LOCAL-2")):
                db.execute(insert(invoices).values(
                    workspace=workspace, id=identifier, data={**INVOICE, "id": identifier, "source": None},
                ))
        with patch.dict(os.environ, {"INVOICEGUARD_ODOO_URL": ""}):
            result = await self.agent.run_cycle()
        self.assertEqual([item["invoice"]["id"] for item in result["drafts_created"]], ["LOCAL-1"])
        self.fetch.assert_not_called()

    async def test_callback_requires_authorized_chat_and_fits_telegram_limit(self):
        draft = await self.new_draft()
        data = f"approve:{draft['id']}:{self.shown(draft)}"
        self.assertLessEqual(len(data.encode()), 64)
        for configured, chat, sent in (("", 1, False), ("1", 2, False), ("1", 1, True)):
            bot = telegram_bot.TelegramApprovalBot(token="", authorized_chat_id=configured)
            query = MagicMock(data=data, answer=AsyncMock(), edit_message_text=AsyncMock())
            query.message.chat.id = chat
            query.from_user.first_name = "Rae"
            await bot._handle_callback(MagicMock(callback_query=query), None)
            self.assertEqual(self.send.called, sent)

    def test_card_names_the_destination(self):
        bot = telegram_bot.TelegramApprovalBot(token="", authorized_chat_id="1")
        with patch.dict(os.environ, {"SMTP_USER": "u", "SMTP_PASSWORD": "p", "SMTP_HOST": "smtp.test"}):
            self.assertIn("REAL EMAIL via smtp.test", bot.format_draft_message("d", INVOICE, CONTENT))
        with patch.dict(os.environ, {"SMTP_USER": "", "SMTP_PASSWORD": ""}):
            self.assertIn("Mailpit", bot.format_draft_message("d", INVOICE, CONTENT))


if __name__ == "__main__":
    unittest.main()
