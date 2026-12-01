import { createFileRoute } from "@tanstack/react-router";
import { AuditLogsPage } from "@/features/invoiceguard/history";
import { pageHead } from "@/features/invoiceguard/metadata";
export const Route = createFileRoute("/audit-logs")({
  head: () =>
    pageHead(
      "Audit Logs",
      "Explore a transparent audit trail of invoice and reminder activity in InvoiceGuard.",
    ),
  component: AuditLogsPage,
});
