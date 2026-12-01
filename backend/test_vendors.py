import json
import os
import unittest
from datetime import date
from unittest.mock import patch

import httpx

from . import vendors


class CurrencyTests(unittest.TestCase):
    def test_odoo_currency_is_kept(self):
        invoice = vendors.normalize_invoice({
            "id": 1, "name": "INV/1", "partner_id": [2, "Example"], "invoice_date": "2026-10-01",
            "invoice_date_due": "2026-10-31", "amount_residual": 10, "currency_id": [20, "INR"], "state": "posted",
        }, date(2026, 11, 30))
        self.assertEqual(invoice["currency"], "INR")


class VendorTransportTests(unittest.TestCase):
    def test_odoo_uses_company_scoped_search_read_and_advances_cursor(self):
        record = {
            "id": 17, "name": "INV/17", "partner_id": [2, "Example Customer"],
            "invoice_date": "2026-10-01", "invoice_date_due": "2026-10-31", "amount_residual": 15.25,
        }
        cursors = []

        def respond(request):
            self.assertEqual(request.url.path, "/json/2/account.move/search_read")
            self.assertEqual(request.headers["authorization"], "Bearer mock")
            self.assertEqual(request.headers["x-odoo-database"], "test")
            body = json.loads(request.content)
            self.assertIn(["company_id", "=", 5], body["domain"])
            self.assertIn(["move_type", "=", "out_invoice"], body["domain"])
            self.assertIn(["state", "=", "posted"], body["domain"])
            cursors.append(body["domain"][-1][2])
            return httpx.Response(200, json=[record] if len(cursors) == 1 else [])

        client = httpx.Client(transport=httpx.MockTransport(respond))
        with patch.dict(os.environ, {
            "INVOICEGUARD_ODOO_URL": "https://odoo.example.test",
            "INVOICEGUARD_ODOO_DATABASE": "test", "INVOICEGUARD_ODOO_COMPANY_ID": "5",
            "INVOICEGUARD_ODOO_API_KEY": "mock",
        }), patch.object(vendors.httpx, "Client", return_value=client), patch.object(vendors, "PAGE_SIZE", 1):
            invoices = vendors.fetch_odoo_invoices()
        self.assertEqual(cursors, [0, 17])
        self.assertEqual(invoices[0]["amount"], 15.25)
        self.assertEqual(invoices[0]["reference"], "INV/17")

    def test_gateway_uses_generic_prompt_and_rejects_invalid_output(self):
        response = httpx.Response(200, json={"choices": [{"message": {"content": "Could you confirm your expected payment date?"}}]})
        response.request = httpx.Request("POST", vendors.GATEWAY)
        with patch.dict(os.environ, {"LOVABLE_API_KEY": "mock"}), patch.object(
            vendors.httpx, "post", return_value=response,
        ) as post:
            self.assertIn("expected payment date", vendors.generate_reminder_copy())
            self.assertEqual(post.call_args.args, (vendors.GATEWAY,))
            self.assertEqual(post.call_args.kwargs["headers"], {"Lovable-API-Key": "mock"})
            self.assertNotIn("INV/17", json.dumps(post.call_args.kwargs["json"]))
            post.return_value = httpx.Response(200, json={"choices": []}, request=response.request)
            with self.assertRaises(vendors.IntegrationError):
                vendors.generate_reminder_copy()
