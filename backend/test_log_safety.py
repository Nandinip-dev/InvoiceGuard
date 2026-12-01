import io
import logging
import unittest

from .log_safety import RedactingFormatter, protect_logs

TOKEN = "1234567890:" + "A" * 35  # Synthetic


class LogSafetyTests(unittest.TestCase):
    def test_token_is_redacted_from_messages_arguments_and_tracebacks(self):
        output = io.StringIO()
        handler = logging.StreamHandler(output)
        handler.setFormatter(RedactingFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")))
        logger = logging.getLogger("log-safety-test")
        logger.propagate = False
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        logger.warning("POST https://api.telegram.org/bot" + TOKEN + "/getMe")
        logger.warning("%s", TOKEN)
        try:
            raise ValueError(f"The token `{TOKEN}` was rejected")
        except ValueError:
            logger.exception("failed")
        self.assertNotIn(TOKEN, output.getvalue())
        self.assertEqual(output.getvalue().count("<redacted>"), 3)
        self.assertIn("bot<redacted>/getMe", output.getvalue())

    def test_protect_logs_covers_root_handlers_once(self):
        root = logging.getLogger()
        handler = logging.StreamHandler(io.StringIO())
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        protect_logs()
        first = handler.formatter
        protect_logs()
        self.assertIsInstance(first, RedactingFormatter)
        self.assertIs(handler.formatter, first)
        self.assertFalse(logging.getLogger("httpx").isEnabledFor(logging.INFO))


if __name__ == "__main__":
    unittest.main()
