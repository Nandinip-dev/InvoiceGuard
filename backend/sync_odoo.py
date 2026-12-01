"""Diagnostic script to test live Odoo connection and retrieve all invoices and partners."""
import os
import sys
from dotenv import load_dotenv

load_dotenv()

from backend import reminders, vendors
from backend.database import engine, timestamp

def test_odoo():
    url = os.getenv("INVOICEGUARD_ODOO_URL")
    api_key = os.getenv("INVOICEGUARD_ODOO_API_KEY")
    db = os.getenv("INVOICEGUARD_ODOO_DATABASE")
    company_id = os.getenv("INVOICEGUARD_ODOO_COMPANY_ID")

    print("=" * 60)
    print("🔌 ODOO LIVE CONNECTION & DATA RETRIEVAL")
    print("=" * 60)
    print(f"URL:        {url}")
    print(f"Database:   {db}")
    print(f"Company ID: {company_id}")
    print(f"API Key:    {'*' * 8 if api_key else 'NOT SET'}")
    print("-" * 60)

    if not url or not api_key or "your-odoo" in url:
        print("⚠️ Odoo credentials not found in .env file.")
        print("Please edit .env and provide your INVOICEGUARD_ODOO_URL and INVOICEGUARD_ODOO_API_KEY.")
        return

    print("Connecting to Odoo and fetching customer invoices...")
    try:
        started = timestamp()
        invs = vendors.fetch_odoo_invoices()
        print(f"\n✅ Successfully retrieved {len(invs)} invoice(s) from Odoo!\n")
        
        overdue = [i for i in invs if i.get("status") == "Overdue"]
        due_soon = [i for i in invs if i.get("status") == "Due soon"]
        paid = [i for i in invs if i.get("status") == "Paid"]

        print(f"📊 Summary:")
        print(f"  • Overdue:  {len(overdue)}")
        print(f"  • Due soon: {len(due_soon)}")
        print(f"  • Paid:     {len(paid)}")
        print("-" * 60)

        for idx, inv in enumerate(invs, 1):
            ref = inv.get("reference") or inv.get("id")
            cust = inv.get("customer")
            status = inv.get("status")
            due = inv.get("dueDate")
            print(f"[{idx}] {ref:<15} | Customer: {cust:<25} | {reminders.amount_label(inv):>16} | Due: {due} | Status: {status}")

        # Optionally sync into local SQLite database so web frontend sees them
        print("\nSyncing retrieved invoices into local workspace database...")
        workspace = os.getenv("INVOICEGUARD_VENDOR_WORKSPACE") or "default"
        with engine.begin() as conn:
            unavailable = reminders.sync_invoices(conn, workspace, invs, started)
            reminders.add_audit(
                conn, workspace, "sync-command",
                f"Synced {len(invs)} Odoo invoices. {unavailable} became unavailable.", "Odoo ERP",
            )
        print("✅ Synced into local database for the web dashboard and agent!")

    except Exception as exc:
        print(f"\n❌ Error connecting to Odoo: {exc}")
        print("\nTroubleshooting tips:")
        print("1. Ensure URL starts with https:// (e.g. https://mycompany.odoo.com)")
        print("2. Ensure Database name is exact (usually your subdomain)")
        print("3. Ensure the API key user has Invoicing / Accounting read permissions in Odoo.")

if __name__ == "__main__":
    test_odoo()
