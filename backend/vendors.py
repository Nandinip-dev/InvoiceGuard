"""Server-side Odoo and AI drafting transports for a designated workspace."""
import json
import os
from datetime import date, datetime, timezone
from decimal import Decimal
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv

load_dotenv()

GATEWAY = "https://ai.gateway.lovable.dev/v1/chat/completions"
PAGE_SIZE = 200
MAX_PAGES = 25
ODOO_FIELDS = ["id", "name", "partner_id", "invoice_date", "invoice_date_due", "amount_residual"]


class IntegrationError(Exception):
    """The upstream service failed or returned unusable data."""


def availability(workspace):
    designated = workspace == os.getenv("INVOICEGUARD_VENDOR_WORKSPACE")
    return {
        "odoo": designated and all(os.getenv(key) for key in (
            "INVOICEGUARD_ODOO_URL", "INVOICEGUARD_ODOO_API_KEY", "INVOICEGUARD_ODOO_COMPANY_ID",
        )),
        "drafting": designated and bool(os.getenv("LOVABLE_API_KEY")),
    }


def normalize_invoice(record, today):
    identifier = record["id"]
    partner = record.get("partner_id")
    reference = record.get("name") or f"INV-{identifier}"
    if type(identifier) is not int or identifier <= 0:
        raise ValueError("Invalid invoice")
    customer = partner[1] if isinstance(partner, list) and len(partner) > 1 and isinstance(partner[1], str) else "Valued Client"
    
    issued_raw = record.get("invoice_date")
    issued = date.fromisoformat(issued_raw) if issued_raw else today
    due_raw = record.get("invoice_date_due")
    due = date.fromisoformat(due_raw) if due_raw else issued
    
    residual = record.get("amount_residual")
    total = record.get("amount_total", 0.0)
    balance_val = residual if residual is not None else total
    balance = Decimal(str(balance_val or 0.0))
    if not balance.is_finite() or balance < 0 or balance > 10**12:
        raise ValueError("Invalid balance")
        
    days_overdue = max(0, (today - due).days) if balance else 0
    state = record.get("state")
    status = "Paid" if balance == 0 and state == "posted" else "Overdue" if days_overdue else "Due soon"
    
    # Currency
    curr = record.get("currency_id")
    currency_name = curr[1] if isinstance(curr, list) and len(curr) > 1 else "USD"
    email = record.get("partner_email") or ""

    return {
        "id": f"ODOO-{identifier}", "reference": reference, "customer": customer, "email": email,
        "initials": "".join(word[0] for word in customer.split()[:2]).upper(),
        "tone": "blue", "invoiceDate": issued.isoformat(), "dueDate": due.isoformat(),
        "amount": float(balance or total), "daysOverdue": days_overdue,
        "status": status,
        "source": "odoo",
        "currency": currency_name,
    }


def fetch_odoo_invoices():
    try:
        url = urlsplit(os.environ["INVOICEGUARD_ODOO_URL"])
        company = int(os.environ["INVOICEGUARD_ODOO_COMPANY_ID"])
        if url.scheme != "https" or not url.hostname or url.username or url.password \
                or url.path.rstrip("/") or url.query or url.fragment or company <= 0:
            raise ValueError("Invalid Odoo configuration")
        endpoint = f"{url.scheme}://{url.netloc}/json/2/account.move/search_read"
        headers = {"Authorization": "Bearer " + os.environ["INVOICEGUARD_ODOO_API_KEY"]}
        if database := os.getenv("INVOICEGUARD_ODOO_DATABASE"):
            headers["X-Odoo-Database"] = database
        today = datetime.now(timezone.utc).date()
        invoices = []
        cursor = 0
        fields = ["id", "name", "partner_id", "invoice_date", "invoice_date_due", "amount_residual", "amount_total", "currency_id", "state"]
        with httpx.Client(timeout=10, follow_redirects=False) as client:
            for _ in range(MAX_PAGES):
                response = client.post(endpoint, headers=headers, json={
                    "domain": [
                        ["move_type", "=", "out_invoice"], ["state", "=", "posted"],
                        ["company_id", "=", company], ["id", ">", cursor],
                    ],
                    "fields": fields, "order": "id asc", "limit": PAGE_SIZE,
                })
                response.raise_for_status()
                batch = response.json()
                if not isinstance(batch, list) or len(batch) > PAGE_SIZE:
                    raise ValueError("Invalid Odoo page")
                
                # Fetch emails for partners
                partner_ids = [r["partner_id"][0] for r in batch if isinstance(r.get("partner_id"), list) and r["partner_id"]]
                partner_emails = {}
                if partner_ids:
                    try:
                        p_endpoint = f"{url.scheme}://{url.netloc}/json/2/res.partner/search_read"
                        p_res = client.post(p_endpoint, headers=headers, json={
                            "domain": [["id", "in", list(set(partner_ids))]],
                            "fields": ["id", "email"],
                        })
                        if p_res.status_code == 200:
                            for p in p_res.json():
                                if p.get("email"):
                                    partner_emails[p["id"]] = p["email"].strip()
                    except Exception:
                        pass

                for record in batch:
                    p_id = record["partner_id"][0] if isinstance(record.get("partner_id"), list) and record["partner_id"] else None
                    if p_id and p_id in partner_emails:
                        record["partner_email"] = partner_emails[p_id]
                    invoice = normalize_invoice(record, today)
                    if record["id"] <= cursor:
                        raise ValueError("Unordered Odoo page")
                    cursor = record["id"]
                    invoices.append(invoice)
                if len(batch) < PAGE_SIZE:
                    return invoices
    except (httpx.HTTPError, ValueError, TypeError, KeyError, ArithmeticError) as error:
        raise IntegrationError("Odoo sync failed") from error
    raise IntegrationError("Odoo result exceeded the supported sync size")


def generate_reminder_copy():
    try:
        response = httpx.post(
            GATEWAY, timeout=20, follow_redirects=False,
            headers={"Lovable-API-Key": os.environ["LOVABLE_API_KEY"]},
            json={
                "model": os.getenv("INVOICEGUARD_AI_MODEL", "google/gemini-2.5-flash"),
                "max_tokens": 350,
                "messages": [{
                    "role": "user",
                    "content": "Write a short, polite follow-up paragraph asking for an expected payment date "
                               "for an overdue invoice, and asking the recipient to disregard it if already paid. "
                               "Return only the paragraph as plain text. Omit names, invoice facts, dates, "
                               "amounts, URLs, payment instructions, signature, greeting, and subject.",
                }],
            },
        )
        response.raise_for_status()
        paragraph = response.json()["choices"][0]["message"]["content"]
        if not isinstance(paragraph, str) or not 20 <= len(paragraph.strip()) <= 1200:
            raise ValueError("Invalid gateway draft")
        return paragraph.strip()
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as error:
        raise IntegrationError("AI drafting failed") from error
