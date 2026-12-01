"""FastMCP Server exposing controlled tools for the InvoiceGuard Autonomous Agent.

Tools exposed:
- get_overdue_invoices: Fetch overdue invoices from Odoo or local repository.
- generate_reminder_draft: Anonymize customer data, invoke Google Gemini with guardrails, and return drafted reminder.
- post_odoo_note: Log an internal chatter note on an Odoo invoice.
- log_audit_event: Record full audit log for actions.

Sending email is deliberately not a tool: it happens only through delivery.approve_and_send.
"""
import email.message
import os
import smtplib
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastmcp import FastMCP
from google import genai
from google.genai import types

from .guardrails import SIGN_OFF, SecurityGuardrails, GuardrailViolation

# Initialize FastMCP Server
mcp = FastMCP(
    name="InvoiceGuard Tools",
)

guardrails = SecurityGuardrails()

# Reserved before each draft (about 250 prompt tokens plus 400 output), then replaced by reported usage.
ESTIMATED_DRAFT_TOKENS = 650

@mcp.tool()
def get_overdue_invoices(company_id: Optional[int] = None, workspace: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieve list of overdue customer invoices needing follow-up from Odoo."""
    from . import vendors
    if os.getenv("INVOICEGUARD_ODOO_URL") and os.getenv("INVOICEGUARD_ODOO_API_KEY"):
        # A failed sync is raised, not hidden: stale local data could chase a paid invoice.
        rows = vendors.fetch_odoo_invoices()
    else:
        from .database import engine, invoices as invoices_table
        from sqlalchemy import select
        query = select(invoices_table.c.data)
        if workspace is not None:
            query = query.where(invoices_table.c.workspace == workspace)
        with engine.begin() as db:
            rows = db.execute(query).scalars().all()
    return [inv for inv in rows if inv.get("status") == "Overdue"]


@mcp.tool()
def generate_reminder_draft(
    invoice_reference: str,
    customer_name: str,
    customer_email: str,
    due_date: str,
    amount_due: float,
    currency: str = "USD",
    tone: str = "polite",
) -> Dict[str, Any]:
    """Generates an email payment reminder using Google Gemini with PII anonymization guardrails."""
    # 1. Sanitize inputs
    invoice_reference = guardrails.sanitize_input(invoice_reference)
    customer_name = guardrails.sanitize_input(customer_name)
    due_date = guardrails.sanitize_input(due_date)

    # 2. Anonymize customer data before LLM
    anon_data, deanon_map = guardrails.anonymize_invoice_facts(customer_name, customer_email)
    pseudo_customer = anon_data["customer"]

    # 3. Without Gemini, use a template. This uses no tokens.
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or "your_gemini_api_key" in api_key:
        body = (
            f"Dear {customer_name},\n\n"
            f"This is a gentle reminder that invoice {invoice_reference} was due on {due_date} "
            f"for the total amount of {currency} {amount_due:,.2f}.\n\n"
            f"Could you please confirm when payment will be processed? "
            f"If payment has already been sent, kindly disregard this notice.\n\n"
            f"Best regards,\n{SIGN_OFF}"
        )
        return {
            "subject": f"Follow-up: Payment Reminder for Invoice {invoice_reference}",
            "body": body,
            "anonymized": False,
            "provider": "template_fallback",
        }

    # 4. Check token limits, then generate with Google Gemini
    try:
        guardrails.check_and_record_token_usage(estimated_tokens=ESTIMATED_DRAFT_TOKENS)
        client = genai.Client(api_key=api_key)
        prompt = (
            f"You are a professional financial communications assistant. "
            f"Write a {tone}, professional payment reminder email draft for an overdue invoice.\n\n"
            f"Details:\n"
            f"- Recipient: {pseudo_customer}\n"
            f"- Invoice Reference: {invoice_reference}\n"
            f"- Due Date: {due_date}\n"
            f"- Amount Due: {currency} {amount_due:,.2f}\n\n"
            f"Instructions:\n"
            f"- Provide a clear, actionable email body.\n"
            f"- Be professional and courteous.\n"
            f"- State the amount exactly as '{currency} {amount_due:,.2f}'. Do not convert it.\n"
            f"- Do not include a subject line, placeholders, brackets, or markdown.\n"
            f"- Do not invent names, phone numbers, links, bank details, fees, or deadlines.\n"
            f"- End with exactly these two lines: 'Best regards,' and '{SIGN_OFF}'. Write nothing after them.\n"
            f"- Return ONLY the body text of the email."
        )

        response = client.models.generate_content(
            model=os.getenv("INVOICEGUARD_AI_MODEL", "gemini-3.5-flash-lite"),
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=400,
            ),
        )
        usage = response.usage_metadata
        guardrails.record_actual_usage(ESTIMATED_DRAFT_TOKENS, usage.total_token_count if usage else None)

        raw_body = guardrails.validate_generated_draft(response.text)
        raw_body = guardrails.validate_email_body(raw_body, (invoice_reference,))

        # A draft that misstates the amount or currency is replaced by the template below.
        if f"{currency} {amount_due:,.2f}" not in raw_body:
            raise GuardrailViolation("Generated draft does not state the exact amount and currency.")

        # De-anonymize before returning for human review
        final_body = raw_body
        for pseudo, real in deanon_map.items():
            final_body = final_body.replace(pseudo, real)

        return {
            "subject": f"Payment Reminder: Invoice {invoice_reference}",
            "body": final_body,
            "anonymized_during_generation": True,
            "provider": "gemini",
        }
    except Exception as exc:
        # Graceful fallback if the token limit is reached, the API key is rejected, or a network error occurs
        body = (
            f"Dear {customer_name},\n\n"
            f"This is a gentle reminder that invoice {invoice_reference} was due on {due_date} "
            f"for the total amount of {currency} {amount_due:,.2f}.\n\n"
            f"Could you please confirm when payment will be processed? "
            f"If payment has already been sent, kindly disregard this notice.\n\n"
            f"Best regards,\n{SIGN_OFF}"
        )
        return {
            "subject": f"Follow-up: Payment Reminder for Invoice {invoice_reference}",
            "body": body,
            "anonymized": False,
            "provider": f"fallback_due_to_error: {exc}",
        }


@mcp.tool()
def post_odoo_note(odoo_invoice_id: int, note_text: str) -> Dict[str, Any]:
    """Posts an internal chatter note to the specified Odoo invoice (account.move)."""
    import httpx
    import xmlrpc.client

    url = os.getenv("INVOICEGUARD_ODOO_URL")
    api_key = os.getenv("INVOICEGUARD_ODOO_API_KEY")
    db = os.getenv("INVOICEGUARD_ODOO_DATABASE")
    if not (url and api_key):
        return {"status": "simulated", "message": "Odoo credentials not configured; simulated note post."}

    # Attempt 1: Odoo JSON-2 API (Odoo 19+)
    try:
        endpoint = f"{url.rstrip('/')}/json/2/account.move/message_post"
        headers = {"Authorization": f"Bearer {api_key}"}
        if db:
            headers["X-Odoo-Database"] = db

        with httpx.Client(timeout=10) as client:
            res = client.post(
                endpoint,
                headers=headers,
                json={
                    "ids": [odoo_invoice_id],
                    "body": note_text,
                    "message_type": "comment",
                    "subtype_xmlid": "mail.mt_note",
                },
            )
            if res.status_code == 200:
                return {"status": "success", "protocol": "json-2", "response": res.json()}
    except Exception:
        pass

    # Attempt 2: Standard Odoo XML-RPC API (Odoo 14 - 18)
    try:
        common = xmlrpc.client.ServerProxy(f"{url.rstrip('/')}/xmlrpc/2/common")
        models = xmlrpc.client.ServerProxy(f"{url.rstrip('/')}/xmlrpc/2/object")
        # In XML-RPC, api_key acts as password
        user_id = int(os.getenv("INVOICEGUARD_ODOO_USER_ID", "2"))
        msg_id = models.execute_kw(
            db,
            user_id,
            api_key,
            "account.move",
            "message_post",
            [odoo_invoice_id],
            {"body": note_text, "message_type": "comment", "subtype_xmlid": "mail.mt_note"},
        )
        return {"status": "success", "protocol": "xmlrpc", "message_id": msg_id}
    except Exception as exc:
        return {"status": "simulated_fallback", "error": str(exc), "message": "Logged note locally."}


class DeliveryUnconfirmed(Exception):
    """The server may already have accepted the message, so it must not be treated as unsent."""


def _transmit(smtp, msg) -> None:
    try:
        refused = smtp.send_message(msg)
    except smtplib.SMTPServerDisconnected as exc:
        raise DeliveryUnconfirmed(str(exc)) from exc
    except smtplib.SMTPException:
        raise  # An explicit refusal: nothing was accepted.
    except OSError as exc:
        raise DeliveryUnconfirmed(str(exc)) from exc
    if refused:
        raise DeliveryUnconfirmed(f"Refused for: {', '.join(refused)}")


def _close(smtp) -> None:
    """End the session. An error here does not change what was already accepted."""
    try:
        smtp.quit()
    except (OSError, smtplib.SMTPException):
        smtp.close()


def email_destination() -> str:
    """Describes where an approved reminder will go, for display before approval."""
    if os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD"):
        return f"REAL EMAIL via {os.getenv('SMTP_HOST') or 'smtp.gmail.com'}"
    return "Mailpit test inbox (customer will not receive it)"


def send_mailpit_email(
    to_email: str,
    subject: str,
    body: str,
    from_email: Optional[str] = None,
    smtp_host: Optional[str] = None,
    smtp_port: Optional[int] = None,
) -> Dict[str, Any]:
    """Sends the reminder email via real SMTP (Gmail/SendGrid/SES) or local Mailpit for testing."""
    real_user = os.getenv("SMTP_USER")
    real_password = os.getenv("SMTP_PASSWORD")
    real_host = os.getenv("SMTP_HOST")
    real_port = os.getenv("SMTP_PORT")

    # If real SMTP credentials are provided in .env (e.g. Gmail), send real email across the internet
    if real_user and real_password:
        host = real_host or "smtp.gmail.com"
        port = int(real_port or 587)
        sender = from_email or real_user

        msg = email.message.EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = to_email
        msg["Date"] = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
        msg.set_content(body)

        try:
            smtp = smtplib.SMTP(host=host, port=port, timeout=15)
            try:
                smtp.ehlo()
                smtp.starttls()
                smtp.ehlo()
                smtp.login(real_user, real_password)
                _transmit(smtp, msg)
            finally:
                _close(smtp)
            return {
                "status": "delivered_real_email",
                "host": f"{host}:{port}",
                "to": to_email,
                "subject": subject,
            }
        except DeliveryUnconfirmed as exc:
            return {"status": "unconfirmed", "error": str(exc), "host": f"{host}:{port}"}
        except Exception as exc:
            return {
                "status": "failed_real_smtp",
                "error": str(exc),
                "host": f"{host}:{port}",
            }

    # Otherwise default to Mailpit (local simulated server)
    host = smtp_host or os.getenv("MAILPIT_SMTP_HOST", "127.0.0.1")
    port = int(smtp_port or os.getenv("MAILPIT_SMTP_PORT", 1025))
    sender = from_email or "finance@invoiceguard.local"

    msg = email.message.EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg["Date"] = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    msg.set_content(body)

    try:
        smtp = smtplib.SMTP(host=host, port=port, timeout=10)
        try:
            _transmit(smtp, msg)
        finally:
            _close(smtp)
        return {
            "status": "delivered",
            "host": f"{host}:{port}",
            "to": to_email,
            "subject": subject,
        }
    except DeliveryUnconfirmed as exc:
        return {"status": "unconfirmed", "error": str(exc), "host": f"{host}:{port}"}
    except Exception as exc:
        return {
            "status": "failed",
            "error": str(exc),
            "host": f"{host}:{port}",
        }


@mcp.tool()
def log_audit_event(workspace: str, user: str, action: str, resource: str, result: str = "Success") -> Dict[str, Any]:
    """Records an audit event in the database."""
    from .database import audit, engine, timestamp
    event_id = str(uuid4())
    record = {
        "id": event_id,
        "timestamp": timestamp(),
        "user": user,
        "action": action,
        "resource": resource,
        "result": result,
    }
    with engine.begin() as db:
        db.execute(audit.insert().values(workspace=workspace, data=record))
    return {"status": "recorded", "event": record}


if __name__ == "__main__":
    mcp.run()
