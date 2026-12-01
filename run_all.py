"""Single-command runner to launch all InvoiceGuard services concurrently:

1. Mailpit Server (SMTP :1025 + Web Inbox :8025)
2. FastAPI Backend API (:8000)
3. Autonomous Scheduler & Telegram Bot Polling
"""
import asyncio
import os
import subprocess
import sys
import threading
import time
import logging

if sys.prefix == sys.base_prefix:
    venv_python = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "Scripts", "python.exe")
    if os.path.exists(venv_python):
        raise SystemExit(subprocess.call([venv_python, *sys.argv]))

# Emoji in the output must not stop startup when an IDE or script captures it.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

from dotenv import load_dotenv

load_dotenv()

import uvicorn
from backend.mailpit_server import start_server as start_mailpit
from backend.log_safety import protect_logs
from backend.scheduler import run_agent_job, bot_instance
from apscheduler.schedulers.asyncio import AsyncIOScheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
protect_logs()
logger = logging.getLogger("InvoiceGuardLauncher")

def run_mailpit_thread():
    logger.info("Starting Mailpit Server (SMTP :1025, Web :8025)...")
    start_mailpit()

def run_fastapi_thread():
    logger.info("Starting FastAPI Backend on http://127.0.0.1:8000...")
    from backend.main import app
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")

async def run_scheduler_async():
    logger.info("Starting Autonomous Scheduler & Telegram Bot...")
    scheduler = AsyncIOScheduler()
    
    # Run immediate scan on startup
    await run_agent_job()

    # Schedule hourly execution
    interval = int(os.getenv("INVOICEGUARD_SCHEDULER_HOURS", "1"))
    scheduler.add_job(run_agent_job, "interval", hours=interval)
    scheduler.start()

    # Start Telegram polling if configured
    if bot_instance.app:
        logger.info("Telegram Bot active. Listening for [Approve] and [Reject] clicks...")
        await bot_instance.app.initialize()
        await bot_instance.app.start()
        await bot_instance.app.updater.start_polling()

    while True:
        await asyncio.sleep(3600)

def main():
    print("=" * 65)
    print("🚀 INVOICEGUARD: FULL SYSTEM LAUNCHER")
    print("=" * 65)
    print("1. Mailpit Web Inbox:   http://127.0.0.1:8025")
    print("2. Mailpit SMTP Server: 127.0.0.1:1025")
    print("3. FastAPI Backend API: http://127.0.0.1:8000")
    telegram = all(os.getenv(key) for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"))
    odoo = all(os.getenv(key) for key in (
        "INVOICEGUARD_ODOO_URL", "INVOICEGUARD_ODOO_API_KEY", "INVOICEGUARD_ODOO_COMPANY_ID",
    ))
    # Only settings are known here; the connections themselves are tried later.
    print(f"4. Telegram Bot:        {'Configured' if telegram else 'Not configured'}")
    print(f"5. Odoo Sync:           {'Configured (connects at each scan)' if odoo else 'Not configured'}")
    print("=" * 65)
    print("💡 To run the React Frontend Dashboard in another terminal:")
    print("   npm run dev")
    print("=" * 65 + "\n")

    # 1. Start Mailpit in background thread
    t_mailpit = threading.Thread(target=run_mailpit_thread, daemon=True)
    t_mailpit.start()

    # 2. Start FastAPI in background thread
    t_api = threading.Thread(target=run_fastapi_thread, daemon=True)
    t_api.start()

    time.sleep(1)

    # 3. Run Scheduler and Telegram Bot on main event loop
    try:
        asyncio.run(run_scheduler_async())
    except (KeyboardInterrupt, SystemExit):
        print("\n🛑 InvoiceGuard services stopped.")

if __name__ == "__main__":
    main()
