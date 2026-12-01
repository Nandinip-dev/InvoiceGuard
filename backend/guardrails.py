"""Security guardrails for InvoiceGuard autonomous agent.

Provides:
- PII & Customer Data Anonymization (masking real partner names & emails before sending prompts to Gemini).
- Token usage limiter & safety monitoring.
- Prompt injection and malicious content sanitization.
"""
import re
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

MAX_PROMPT_CHARS = 4000
MAX_RESPONSE_TOKENS = 600

class GuardrailViolation(Exception):
    """Raised when an input or output fails security checks."""

# Unfilled template text such as "[Your Name]", "<Company>", "{{date}}", or a bare "Your Name".
PLACEHOLDER = re.compile(
    r"\[[^\]\n]{2,80}\]|<[A-Za-z][^>\n]{1,80}>|\{[^}\n]{1,80}\}|\byour (?:full )?(?:name|title|position)\b",
    re.IGNORECASE,
)
SUBJECT_LINE = re.compile(r"\A\s*\**subject\**\s*:[^\n]*\n+", re.IGNORECASE)
SIGN_OFF = "Finance Team"


class SecurityGuardrails:
    def __init__(self, max_daily_tokens: int = 100000):
        self.max_daily_tokens = max_daily_tokens
        self.used_tokens = 0
        self.usage_day = self._today()

    @staticmethod
    def _today():
        return datetime.now(timezone.utc).date()

    def _start_new_day(self):
        """Resets usage when the UTC date changes."""
        today = self._today()
        if today != self.usage_day:
            self.usage_day = today
            self.used_tokens = 0

    def anonymize_invoice_facts(self, customer: str, email: str) -> Tuple[Dict[str, str], Dict[str, str]]:
        """
        Anonymizes customer name and email to prevent leaking sensitive PII to external LLMs.
        Returns (anonymized_dict, mapping_to_deanonymize).
        """
        pseudonym_name = "Valued Customer"
        pseudonym_email = "billing-contact@client.corp"

        anonymized = {
            "customer": pseudonym_name,
            "email": pseudonym_email,
        }
        mapping = {
            pseudonym_name: customer,
            pseudonym_email: email,
        }
        return anonymized, mapping

    def sanitize_input(self, text: str) -> str:
        """Strip dangerous characters or prompt injection attempts."""
        if not text:
            return ""
        if len(text) > MAX_PROMPT_CHARS:
            raise GuardrailViolation(f"Input exceeds maximum allowed character limit ({MAX_PROMPT_CHARS})")

        # Basic prompt injection checks
        injection_patterns = [
            r"ignore\s+(all\s+)?(previous|prior)\s+instructions",
            r"system\s*:\s*you\s+are",
            r"<script[\s\S]*?>[\s\S]*?<\/script>",
        ]
        for pattern in injection_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                raise GuardrailViolation("Potential prompt injection pattern detected in input data.")

        return text.strip()

    def check_and_record_token_usage(self, estimated_tokens: int):
        """Reserves tokens before a request, or raises if the daily limit would be exceeded."""
        self._start_new_day()
        if self.used_tokens + estimated_tokens > self.max_daily_tokens:
            raise GuardrailViolation("Daily token limit exceeded. Throttling requests.")
        self.used_tokens += estimated_tokens

    def record_actual_usage(self, estimated_tokens: int, actual_tokens: Optional[int]):
        """Replaces a reservation with the usage the model reported, if it reported any."""
        if actual_tokens is None:
            return
        self._start_new_day()
        self.used_tokens = max(0, self.used_tokens + actual_tokens - estimated_tokens)

    def validate_generated_draft(self, text: str) -> str:
        """Validates that output is clean, safe, and doesn't contain forbidden patterns."""
        if not text or len(text.strip()) < 20:
            raise GuardrailViolation("Generated draft is empty or too short.")
        if len(text) > 2500:
            raise GuardrailViolation("Generated draft exceeds maximum allowable length.")
        
        # Ensure model didn't spit out code or markdown execution blocks
        if "```" in text:
            # Clean off any accidental codeblocks
            text = re.sub(r"```[a-zA-Z]*", "", text).replace("```", "")

        return text.strip()

    def validate_email_body(self, text: str, facts: Tuple[str, ...] = ()) -> str:
        """Returns a body that is ready to send, or raises so that the template is used instead."""
        body = SUBJECT_LINE.sub("", text).strip()
        # Invoice facts may legitimately contain brackets, so they are ignored in this check.
        remaining = body
        for fact in facts:
            if fact:
                remaining = remaining.replace(fact, "")
        if PLACEHOLDER.search(remaining):
            raise GuardrailViolation("Generated draft contains an unfilled placeholder.")
        # A missing sign-off also means the text was cut short.
        if not body.endswith(SIGN_OFF):
            raise GuardrailViolation("Generated draft does not end with the expected sign-off.")
        return body
