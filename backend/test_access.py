import os
import tempfile
import unittest
from datetime import date
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from sqlalchemy import insert

test_directory = tempfile.TemporaryDirectory()
os.environ["INVOICEGUARD_DATABASE_URL"] = "sqlite:///" + test_directory.name + "/test.db"
os.environ["INVOICEGUARD_FRONTEND_ORIGINS"] = "https://frontend.example.test"
os.environ["INVOICEGUARD_INSECURE_LOCAL_COOKIE"] = "0"  # A local .env must not weaken these checks.

from .database import accounts, drafts, engine, memberships, metadata, workspaces
from .main import app, hasher
from . import delivery, reminders, vendors
from .database import invoices

# These tests drop every table. Refuse to run if another module already opened a different database.
if not str(engine.url.database).startswith(test_directory.name):
    raise RuntimeError("Run backend.test_access in its own process; it must use its temporary database.")

ORIGIN = "https://frontend.example.test"
PASSWORD = "synthetic-test-password"


class AuthorizationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        metadata.drop_all(engine)
        metadata.create_all(engine)
        with engine.begin() as db:
            db.execute(insert(workspaces), [{"id": "finance", "name": "Finance"}, {"id": "other", "name": "Other"}])
            password_hash = hasher.hash(PASSWORD)
            for role in ("admin", "reviewer", "viewer"):
                email = f"{role}@example.test"
                db.execute(insert(accounts).values(email=email, name=role, password_hash=password_hash))
                db.execute(insert(memberships).values(email=email, workspace="finance", role=role))
            db.execute(insert(memberships).values(email="reviewer@example.test", workspace="other", role="reviewer"))
            for workspace, identifier in (("finance", "shared"), ("finance", "rejectable"), ("other", "shared"), ("other", "private")):
                db.execute(insert(drafts).values(workspace=workspace, id=identifier, status="Pending", data={
                    "id": identifier, "status": "Pending", "invoiceId": "example",
                    "subject": workspace, "body": "Sample reminder", "generatedAt": "2026-11-30T00:00:00Z",
                }))
        self.client = await self.enterAsyncContext(AsyncClient(transport=ASGITransport(app=app), base_url="https://api.example.test"))
        self.headers = {"Origin": ORIGIN}

    async def login(self, role="reviewer", workspace="finance"):
        response = await self.client.post("/api/session", headers={"Origin": ORIGIN}, json={
            "email": f"{role}@example.test", "workspace": workspace, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("HttpOnly", response.headers["set-cookie"])
        self.assertIn("Secure", response.headers["set-cookie"])
        self.assertIn("no-store", response.headers["cache-control"])
        self.headers["X-InvoiceGuard-Session"] = response.json()["sessionScope"]

    async def test_anonymous_and_untrusted_origin(self):
        self.assertEqual((await self.client.get("/api/dashboard")).status_code, 401)
        self.assertEqual((await self.client.post("/api/session", json={})).status_code, 403)
        self.assertEqual((await self.client.post("/api/reminders/shared/approve", headers=self.headers)).status_code, 401)

    async def test_viewer_can_read_but_cannot_edit_or_review(self):
        await self.login("viewer")
        dashboard = (await self.client.get("/api/dashboard")).json()
        self.assertEqual({draft["id"] for draft in dashboard["drafts"]}, {"shared", "rejectable"})
        self.assertEqual((await self.client.patch("/api/reminders/shared", headers=self.headers, json={"subject": "Edit", "body": "Edit"})).status_code, 403)
        self.assertEqual((await self.client.post("/api/reminders/shared/approve", headers=self.headers)).status_code, 403)
        self.assertEqual((await self.client.post("/api/reminders/shared/reject", headers=self.headers)).status_code, 403)
        self.assertEqual((await self.client.get("/api/audit-logs")).json(), [])

    async def test_reviewer_state_transitions_and_audit(self):
        await self.login()
        self.assertEqual((await self.client.post("/api/reminders/private/approve", headers=self.headers)).status_code, 404)
        edit = await self.client.patch("/api/reminders/shared", headers=self.headers, json={"subject": "Updated", "body": "Updated"})
        self.assertEqual(edit.status_code, 200, edit.text)
        approval = await self.client.post("/api/reminders/shared/approve", headers=self.headers)
        self.assertEqual(approval.status_code, 200, approval.text)
        self.assertEqual(approval.json()["status"], "Approved")
        self.assertEqual((await self.client.post("/api/reminders/shared/reject", headers=self.headers)).status_code, 409)
        self.assertEqual((await self.client.post("/api/reminders/rejectable/reject", headers=self.headers)).json()["status"], "Rejected")
        events = (await self.client.get("/api/audit-logs")).json()
        self.assertEqual([event["action"] for event in events], ["Rejected reminder", "Approved reminder", "Edited reminder draft"])
        self.assertEqual({event["user"] for event in events}, {"reviewer@example.test"})
        self.assertEqual((await self.client.get("/api/dashboard")).json()["emails"], [])

    async def test_web_approval_sends_the_confirmed_version_once(self):
        invoice = {
            "id": "example", "reference": "INV/1", "customer": "Example", "email": "billing@example.test",
            "initials": "E", "tone": "blue", "invoiceDate": "2026-10-01", "dueDate": "2026-10-31",
            "amount": 15.25, "daysOverdue": 30, "status": "Overdue",
        }
        with engine.begin() as db:
            db.execute(insert(invoices).values(workspace="finance", id="example", data=invoice))
        approve = "/api/reminders/shared/approve"
        with patch.dict(os.environ, {
            "INVOICEGUARD_VENDOR_WORKSPACE": "finance", "SMTP_USER": "u", "SMTP_PASSWORD": "p",
        }), patch.object(delivery, "send_mailpit_email", return_value={
            "status": "delivered_real_email", "host": "smtp.test",
        }) as send:
            await self.login("viewer")
            dashboard = (await self.client.get("/api/dashboard")).json()
            self.assertEqual(dashboard["capabilities"]["email"], "real")
            shown = next(draft["revision"] for draft in dashboard["drafts"] if draft["id"] == "shared")
            confirmed = {"revision": shown, "email": "real"}
            self.assertEqual((await self.client.post(approve, headers=self.headers, json=confirmed)).status_code, 403)
            await self.login()
            for body in (None, {"revision": shown, "email": "test"}, {"revision": "old", "email": "real"}):
                response = await self.client.post(approve, headers=self.headers, json=body)
                self.assertEqual(response.status_code, 409, response.text)
            await self.client.patch("/api/reminders/shared", headers=self.headers, json={"subject": "New", "body": "New"})
            self.assertEqual((await self.client.post(approve, headers=self.headers, json=confirmed)).status_code, 409)
            send.assert_not_called()
            confirmed["revision"] = reminders.revision({"subject": "New", "body": "New"}, invoice["email"])
            response = await self.client.post(approve, headers=self.headers, json=confirmed)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["delivery"]["status"], "Sent")
            self.assertEqual((await self.client.post(approve, headers=self.headers, json=confirmed)).status_code, 409)
            send.assert_called_once_with(to_email="billing@example.test", subject="New", body="New")
            dashboard = (await self.client.get("/api/dashboard")).json()
            self.assertEqual([email["status"] for email in dashboard["emails"]], ["Sent"])
            self.assertEqual(
                [(event["user"], event["action"]) for event in dashboard["audit"][:2]],
                [("reviewer@example.test", "Sent reminder email"), ("reviewer@example.test", "Approved reminder")],
            )
            await self.login(workspace="other")
            response = await self.client.post("/api/reminders/private/approve", headers=self.headers)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertNotIn("delivery", response.json())
            send.assert_called_once()

    async def test_stale_workspace_cannot_review_or_read_using_new_session(self):
        await self.login()
        old_headers = self.headers.copy()
        await self.login(workspace="other")
        self.assertEqual((await self.client.get("/api/dashboard", headers=old_headers)).status_code, 401)
        self.assertEqual((await self.client.post("/api/reminders/shared/approve", headers=old_headers)).status_code, 401)
        self.assertEqual((await self.client.get("/api/audit-logs")).json(), [])

    async def test_sign_out_revokes_session(self):
        await self.login()
        token = self.client.cookies.get("invoiceguard_session")
        response = await self.client.post("/api/session/logout", headers=self.headers)
        self.assertEqual(response.status_code, 204)
        self.client.cookies.set("invoiceguard_session", token)
        self.assertEqual((await self.client.get("/api/session")).status_code, 401)

    async def test_sync_and_drafting_respect_roles_and_refresh_balances(self):
        invoice = vendors.normalize_invoice({
            "id": 17, "name": "INV/2026/17", "partner_id": [2, "Example Customer"],
            "invoice_date": "2026-10-01", "invoice_date_due": "2026-10-31", "amount_residual": 15.25,
            "currency_id": [20, "INR"],
        }, date(2026, 11, 30))
        sync = "/api/invoices/sync"
        generate = "/api/reminders/generate"
        with patch.dict(os.environ, {
            "INVOICEGUARD_VENDOR_WORKSPACE": "finance", "INVOICEGUARD_ODOO_URL": "https://odoo.example.test",
            "INVOICEGUARD_ODOO_COMPANY_ID": "1", "INVOICEGUARD_ODOO_API_KEY": "mock",
            "LOVABLE_API_KEY": "mock",
        }), patch.object(vendors, "fetch_odoo_invoices", return_value=[invoice]) as fetch, patch.object(
            vendors, "generate_reminder_copy", return_value="Could you confirm the expected payment date?",
        ) as draft_copy:
            await self.login("viewer")
            self.assertEqual((await self.client.post(generate, headers=self.headers, json={})).status_code, 403)
            await self.login("reviewer")
            self.assertEqual((await self.client.post(sync, headers=self.headers)).status_code, 403)
            await self.login("admin")
            for _ in range(2):
                response = await self.client.post(sync, headers=self.headers)
                self.assertEqual(response.json(), {"count": 1})
            self.assertEqual((await self.client.get("/api/invoices")).json(), [invoice])
            await self.login()
            for expected in (1, 0):
                response = await self.client.post(generate, headers=self.headers, json={})
                self.assertEqual(response.json(), {"count": expected})
            draft_copy.assert_called_once_with()
            drafts_list = (await self.client.get("/api/reminders")).json()
            pending = next(draft for draft in drafts_list if draft["invoiceId"] == "ODOO-17")
            self.assertIn("INR 15.25", pending["body"])
            self.assertEqual(pending["status"], "Pending")
            await self.login("admin")
            fetch.side_effect = vendors.IntegrationError("Odoo sync failed")
            self.assertEqual((await self.client.post(sync, headers=self.headers)).status_code, 502)
            self.assertEqual((await self.client.get("/api/invoices")).json(), [invoice])
            fetch.side_effect = None
            fetch.return_value = []
            self.assertEqual((await self.client.post(sync, headers=self.headers)).json(), {"count": 0})
            self.assertEqual((await self.client.get("/api/invoices/ODOO-17")).json()["status"], "Unavailable")
            approval = await self.client.post(f"/api/reminders/{pending['id']}/approve", headers=self.headers)
            self.assertEqual(approval.status_code, 409)
            await self.login(workspace="other")
            self.assertEqual((await self.client.get("/api/invoices")).json(), [])
            self.assertEqual((await self.client.post(generate, headers=self.headers, json={})).status_code, 503)


def tearDownModule():
    engine.dispose()
    test_directory.cleanup()


if __name__ == "__main__":
    unittest.main()
