"""Zero-dependency local Mailpit-compatible test email server and Web UI.

Runs:
- SMTP Server on 127.0.0.1:1025
- Web UI on http://127.0.0.1:8025 to view all sent reminder emails in real time!
"""
import asyncio
import email
from email import policy
import json
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any

from aiosmtpd.controller import Controller
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

logger = logging.getLogger("MailpitLocal")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# In-memory store of captured emails
INBOX: List[Dict[str, Any]] = []

class MailpitSMTPHandler:
    async def handle_DATA(self, server, session, envelope):
        raw_content = envelope.content.decode("utf8", errors="replace")
        msg = email.message_from_string(raw_content, policy=policy.default)
        
        body = ""
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    body = part.get_content()
                    break
        else:
            body = msg.get_content()

        record = {
            "id": len(INBOX) + 1,
            "from": envelope.mail_from or msg.get("From", ""),
            "to": envelope.rcpt_tos or [msg.get("To", "")],
            "subject": msg.get("Subject", "(No Subject)"),
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "body": body,
        }
        INBOX.insert(0, record)
        logger.info(f"📨 New Email Captured! To: {record['to']} | Subject: {record['subject']}")
        return "250 OK"

# Web UI
app = FastAPI(title="Mailpit Web Inbox")

@app.get("/", response_class=HTMLResponse)
def view_inbox():
    rows_html = ""
    for email_item in INBOX:
        to_str = ", ".join(email_item["to"]) if isinstance(email_item["to"], list) else email_item["to"]
        rows_html += f"""
        <div style="background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 18px; margin-bottom: 16px;">
            <div style="display: flex; justify-content: space-between; margin-bottom: 8px;">
                <span style="font-weight: 600; color: #38bdf8; font-size: 1.1rem;">{email_item['subject']}</span>
                <span style="color: #94a3b8; font-size: 0.85rem;">{email_item['date']}</span>
            </div>
            <div style="color: #cbd5e1; font-size: 0.9rem; margin-bottom: 4px;">
                <strong>To:</strong> <span style="color: #f1f5f9;">{to_str}</span>
            </div>
            <div style="color: #cbd5e1; font-size: 0.9rem; margin-bottom: 12px;">
                <strong>From:</strong> <span style="color: #f1f5f9;">{email_item['from']}</span>
            </div>
            <div style="background: #0f172a; border-radius: 6px; padding: 14px; color: #e2e8f0; font-family: monospace; white-space: pre-wrap; line-height: 1.5; font-size: 0.95rem;">
{email_item['body']}
            </div>
        </div>
        """

    if not rows_html:
        rows_html = """
        <div style="text-align: center; padding: 60px 20px; color: #94a3b8;">
            <p style="font-size: 1.2rem; margin-bottom: 8px;">📭 Your Mailpit Inbox is Empty</p>
            <p style="font-size: 0.9rem;">Approve an invoice reminder draft on Telegram to see it delivered here!</p>
        </div>
        """

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Mailpit Local Email Testing</title>
        <meta charset="utf-8">
        <meta http-equiv="refresh" content="3">
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                background-color: #0b0f19;
                color: #f8fafc;
                margin: 0;
                padding: 30px;
            }}
            .container {{
                max-width: 900px;
                margin: 0 auto;
            }}
            .header {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                border-bottom: 1px solid #1e293b;
                padding-bottom: 20px;
                margin-bottom: 24px;
            }}
            .badge {{
                background: #0284c7;
                color: white;
                padding: 4px 10px;
                border-radius: 12px;
                font-size: 0.8rem;
                font-weight: bold;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <div>
                    <h1 style="margin: 0; font-size: 1.6rem; color: #f8fafc;">📬 Mailpit Local Email Server</h1>
                    <p style="margin: 4px 0 0 0; color: #64748b; font-size: 0.9rem;">Listening on SMTP port <strong>1025</strong> | Auto-refreshes every 3s</p>
                </div>
                <div>
                    <span class="badge">{len(INBOX)} Messages</span>
                </div>
            </div>
            {rows_html}
        </div>
    </body>
    </html>
    """

@app.get("/api/messages")
def get_messages():
    return JSONResponse(INBOX)

def start_server():
    # Start SMTP controller on port 1025
    controller = Controller(MailpitSMTPHandler(), hostname="127.0.0.1", port=1025)
    controller.start()
    logger.info("✅ SMTP Server started on 127.0.0.1:1025")
    logger.info("✅ Web Inbox UI accessible at http://127.0.0.1:8025")

    try:
        uvicorn.run(app, host="127.0.0.1", port=8025, log_level="warning")
    finally:
        controller.stop()

if __name__ == "__main__":
    start_server()
