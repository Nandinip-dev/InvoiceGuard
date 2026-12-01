"""Interactive script to simulate human approval of a reminder draft.

Executes:
1. Agent scan & draft generation.
2. Displays the pending draft for review.
3. Prompts for Human Decision: (A)pprove or (R)eject.
4. If Approved: Sends email (real SMTP if configured, otherwise Mailpit) and logs the result.
5. If Rejected: Records audit trail and cancels dispatch.
"""
import asyncio
import os
import sys

from backend.agent import AutonomousInvoiceGuardAgent
from backend import reminders
from backend.mcp_server import email_destination

async def main():
    agent = AutonomousInvoiceGuardAgent()
    print("\n🔍 Running autonomous invoice scan...")
    result = await agent.run_cycle()

    drafts = result.get("drafts_created", [])
    if not drafts:
        if result["error"]:
            print(f"Scan failed: {result['error']}. No drafts were created.")
        elif not result["overdue_count"]:
            print("No overdue invoices, so no drafts were created.")
        else:
            print("No new drafts. Pending drafts can be reviewed in the web app.")
        return

    first = drafts[0]
    inv = first["invoice"]
    draft = first["draft"]

    print("\n" + "=" * 60)
    print("👤 HUMAN-IN-THE-LOOP APPROVAL TERMINAL")
    print("=" * 60)
    print(f"📄 Invoice:  {inv.get('reference') or inv.get('id')}")
    print(f"🏢 Customer: {inv.get('customer')}")
    print(f"💰 Amount:   {reminders.amount_label(inv)}")
    print(f"📅 Due Date: {inv.get('dueDate')} ({inv.get('daysOverdue')} days overdue)")
    print("-" * 60)
    print("✉️ EMAIL DRAFT SUBJECT:")
    print(draft.get('subject'))
    print("\n✉️ EMAIL DRAFT BODY:")
    print(draft.get('body'))
    print("=" * 60)

    print(f"To: {inv.get('email') or 'NO EMAIL ADDRESS'} | Delivery: {email_destination()}")
    choice = input("\n👉 Choose decision: [A] Approve & Send, [R] Reject: ").strip().lower()

    if choice == "a":
        print("\n🚀 Approving and executing post-approval workflow...")
        try:
            approval = await agent.approve_and_send(
                draft["id"], "Terminal reviewer", reminders.revision(draft, inv.get("email")),
            )
        except reminders.ReminderConflict as error:
            print(f"\n⚠️ {error}. Nothing was sent.")
            return
        delivery = approval["draft"]["delivery"]
        print("\n✅ DECISION: APPROVED")
        print(f"• Email: {delivery['status']} to {delivery['recipient']} {delivery.get('error', '')}")
        print(f"• Odoo chatter note: {approval['odoo_note']}")
        print("• Audit log: recorded")
    elif choice == "r":
        agent.reject(draft["id"], "Terminal reviewer")
        print("\n❌ DECISION: REJECTED")
        print("• Email was NOT sent.")
    else:
        print("\nNo decision made. The draft is still pending.")


if __name__ == "__main__":
    asyncio.run(main())
