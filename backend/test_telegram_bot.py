import unittest
from backend.telegram_bot import TelegramApprovalBot

class TestTelegramBotApproval(unittest.TestCase):
    def setUp(self):
        self.bot = TelegramApprovalBot(token="", authorized_chat_id="123456789")

    def test_format_draft_message(self):
        invoice = {
            "id": "INV-100",
            "reference": "INV/2026/0100",
            "customer": "Wayne Enterprises",
            "amount": 5400.0,
            "dueDate": "2026-11-20",
            "daysOverdue": 10,
        }
        draft = {
            "subject": "Payment Reminder",
            "body": "Please process payment for invoice INV/2026/0100.",
        }
        formatted = self.bot.format_draft_message("draft-1", invoice, draft)
        self.assertIn("INV/2026/0100", formatted)
        self.assertIn("Wayne Enterprises", formatted)
        self.assertIn("5,400.00", formatted)
        self.assertIn("Please process payment", formatted)

    def test_mock_send_draft(self):
        invoice = {
            "id": "INV-100",
            "reference": "INV/2026/0100",
            "customer": "Wayne Enterprises",
            "amount": 5400.0,
            "dueDate": "2026-11-20",
            "daysOverdue": 10,
        }
        draft = {
            "subject": "Payment Reminder",
            "body": "Please process payment.",
        }
        import asyncio
        result = asyncio.run(self.bot.send_draft_for_approval("draft-1", invoice, draft))
        self.assertFalse(result)  # Telegram never received it, so it must be retried.

if __name__ == "__main__":
    unittest.main()
