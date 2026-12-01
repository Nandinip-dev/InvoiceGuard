import { createFileRoute } from "@tanstack/react-router";
import { InvoicesPage } from "@/features/invoiceguard/invoices";
import { pageHead } from "@/features/invoiceguard/metadata";
export const Route = createFileRoute("/invoices")({
  validateSearch: (search: Record<string, unknown>): { q?: string; status?: string } => ({
    ...(typeof search["q"] === "string" ? { q: search["q"] } : {}),
    ...(typeof search["status"] === "string" &&
    ["Overdue", "Due soon", "Paid", "Unavailable"].includes(search["status"])
      ? { status: search["status"] }
      : {}),
  }),
  head: () =>
    pageHead(
      "Invoices",
      "Manage customer invoices, filter overdue balances, and review payment details in InvoiceGuard.",
    ),
  component: InvoiceRoute,
});
function InvoiceRoute() {
  const { q, status } = Route.useSearch();
  return <InvoicesPage initialSearch={q || ""} initialStatus={status || "All statuses"} />;
}
