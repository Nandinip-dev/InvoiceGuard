import { createFileRoute } from "@tanstack/react-router";
import { IntegrationsPage } from "@/features/invoiceguard/integrations";
import { pageHead } from "@/features/invoiceguard/metadata";
export const Route = createFileRoute("/integrations")({
  head: () =>
    pageHead(
      "Integrations",
      "Manage Odoo ERP, Google Gemini, Telegram, and Mailpit integration readiness.",
    ),
  component: IntegrationsPage,
});
