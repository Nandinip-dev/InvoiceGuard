"""Keeps the Telegram bot token out of logs."""
import logging
import re

# Request URLs contain "bot<token>"; some error messages contain the bare token.
TOKEN = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")


class RedactingFormatter(logging.Formatter):
    """Redacts the finished text, so messages, arguments, and tracebacks are all covered."""

    def __init__(self, inner):
        super().__init__()
        self.inner = inner

    def format(self, record):
        return TOKEN.sub("<redacted>", self.inner.format(record))


def protect_logs():
    """Call after logging.basicConfig. Safe to call more than once."""
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    for handler in logging.getLogger().handlers:
        if not isinstance(handler.formatter, RedactingFormatter):
            handler.setFormatter(RedactingFormatter(handler.formatter or logging.Formatter()))
