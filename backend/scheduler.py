"""Hourly Scheduler for InvoiceGuard Autonomous Agent.

Runs:
1. Hourly automated overdue invoice scan and AI draft generation.
2. Dispatches drafts to Telegram for Human-in-the-Loop review.
3. Keeps Telegram bot alive for interactive callbacks.
"""
import asyncio
import os
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .agent import AutonomousInvoiceGuardAgent
from .telegram_bot import bot_instance

logger = logging.getLogger("InvoiceGuardScheduler")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


async def run_agent_job():
    logger.info("Executing scheduled hourly agent scan...")
    try:
        agent = AutonomousInvoiceGuardAgent(workspace=os.getenv("INVOICEGUARD_VENDOR_WORKSPACE", "default"))
        result = await agent.run_cycle()
        logger.info(f"Scan {'failed' if result.get('error') else 'complete'}. Overdue detected: {result.get('overdue_count')}, Drafts generated: {len(result.get('drafts_created', []))}")
    except Exception as exc:
        logger.error(f"Error executing agent scan: {exc}", exc_info=True)


async def main():
    scheduler = AsyncIOScheduler()
    # Run once immediately at startup
    await run_agent_job()

    # Schedule hourly execution
    interval_hours = int(os.getenv("INVOICEGUARD_SCHEDULER_HOURS", "1"))
    scheduler.add_job(run_agent_job, "interval", hours=interval_hours)
    scheduler.start()
    logger.info(f"Scheduler started. Running every {interval_hours} hour(s).")

    # Start Telegram polling if configured
    if bot_instance.app:
        logger.info("Starting Telegram Bot long-polling loop...")
        await bot_instance.app.initialize()
        await bot_instance.app.start()
        await bot_instance.app.updater.start_polling()

    # Keep running
    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Shutting down scheduler...")
        scheduler.shutdown()
        if bot_instance.app:
            await bot_instance.app.updater.stop()
            await bot_instance.app.stop()
            await bot_instance.app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
