# InvoiceGuard – Autonomous Odoo AI Agent

InvoiceGuard is an AI-powered accounts receivable automation system that connects to Odoo ERP, identifies overdue customer invoices, drafts polite payment reminder emails with Google Gemini, and routes them through a **Human-in-the-Loop (HITL) approval** workflow (web app or Telegram) before dispatching emails and logging internal notes back to Odoo.

---

## Architecture

```text
┌────────────────────────────────────────────────────────────────────────┐
│                          Hourly Scheduler                              │
│                       (backend/scheduler.py)                           │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│                      Autonomous AI Agent Core                          │
│                        (backend/agent.py)                              │
│  • Security Guardrails (backend/guardrails.py):                        │
│    - PII & customer data anonymisation before LLM calls                │
│    - Prompt injection sanitization & output validation                 │
│    - Daily token usage limits                                          │
│  • FastMCP Tool Server (backend/mcp_server.py):                        │
│    - get_overdue_invoices, generate_reminder_draft,                    │
│      post_odoo_note, log_audit_event (email only after approval)       │
└──────────────┬───────────────────┬─────────────────────────────────────┘
               │ (fetch invoices)  │ (propose drafts)
               ▼                   ▼
    ┌──────────────────────┐  ┌──────────────────────────────────────────┐
    │       Odoo ERP       │  │        Telegram Bot Approval             │
    │  - account.move API  │  │       (backend/telegram_bot.py)          │
    │  - res.partner email │  │  • Sends draft card to authorized chat   │
    └──────────────────────┘  │  • Inline [Approve & Send] / [Reject]    │
               ▲              └────────────────────┬─────────────────────┘
               │ (post internal note)              │ (upon approval)
               │                                   ▼
               └───────────────────────┌─────────────────────────────────┐
                                       │     Email Delivery & Audit      │
                                       │  • Mailpit local SMTP (:1025)   │
                                       │    & Web Inbox (:8025)          │
                                       │  • Optional real Gmail SMTP     │
                                       │  • Immutable DB audit logging   │
                                       └─────────────────────────────────┘
```

---

## Quick Start (Windows / Local)

### 1. Configure Environment (`.env`)

Copy `.env.example` to `.env` and fill in your credentials:

```powershell
Copy-Item .env.example .env
```

Key settings in `.env`:
- **Odoo ERP:** `INVOICEGUARD_ODOO_URL`, `INVOICEGUARD_ODOO_DATABASE`, `INVOICEGUARD_ODOO_COMPANY_ID`, `INVOICEGUARD_ODOO_API_KEY`
- **Google Gemini:** `GEMINI_API_KEY`, `INVOICEGUARD_AI_MODEL=gemini-3.5-flash-lite`
- **Telegram HITL Bot:** `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
- **Mailpit (Local Testing):** `MAILPIT_SMTP_HOST=127.0.0.1`, `MAILPIT_SMTP_PORT=1025`
- **Optional Real Gmail SMTP:** `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER`, `SMTP_PASSWORD` (Google App Password)

### 2. Run the Complete Backend Stack

Start Mailpit (SMTP `:1025` + Web Inbox `:8025`), FastAPI (`:8000`), the hourly scheduler, and the Telegram approval listener in one command:

```powershell
.venv\Scripts\python.exe run_all.py
```

- **Mailpit Web Inbox:** `http://127.0.0.1:8025`
- **FastAPI Backend:** `http://127.0.0.1:8000`

### 3. Run the React Dashboard Frontend

In a second terminal:

```powershell
npm ci
npm run dev
```

Open the URL printed by Vite (typically `http://localhost:3000` or `http://127.0.0.1:3000`).

---

## Docker Compose

To run Mailpit, the autonomous agent scheduler, and the FastAPI API in containers:

```sh
docker compose up --build
```

The API and the agent share one database in the `invoiceguard-data` volume. Create your first account before signing in:

```sh
docker compose run --rm api python -m backend.manage account --email you@example.com --workspace default --workspace-name "Finance" --name "Your Name" --role admin
```

- **Mailpit Web UI:** `http://localhost:8025`
- **FastAPI API:** `http://localhost:8000`

---

## Useful CLI Commands

| Command | Purpose |
|---|---|
| `.venv\Scripts\python.exe run_all.py` | Launch Mailpit, FastAPI, hourly scheduler, and Telegram bot |
| `.venv\Scripts\python.exe -m backend.sync_odoo` | Test Odoo connection and sync invoices into local DB |
| `.venv\Scripts\python.exe -m backend.agent` | Run a single autonomous scan and send drafts to Telegram |
| `.venv\Scripts\python.exe -m backend.test_approval` | Interactive CLI simulator for approving/rejecting drafts |
| `.venv\Scripts\python.exe -m backend.mailpit_server` | Run only the local Mailpit SMTP server and Web Inbox |
| `.venv\Scripts\python.exe -m backend.scheduler` | Run only the hourly scheduler and Telegram bot listener |

---

## Verification & Tests

Run backend unit tests:

```powershell
.venv\Scripts\python.exe -m unittest backend.test_agent_mcp backend.test_vendors backend.test_telegram_bot backend.test_reminders backend.test_log_safety -v
.venv\Scripts\python.exe -m unittest backend.test_access -v
```

Run frontend checks:

```powershell
npm run typecheck
npm run lint
npm test
npm run build
```
