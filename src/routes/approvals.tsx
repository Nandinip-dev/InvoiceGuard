import { createFileRoute } from "@tanstack/react-router";
import { RemindersPage } from "@/features/invoiceguard/reminders";
import { pageHead } from "@/features/invoiceguard/metadata";
export const Route = createFileRoute("/approvals")({
  head: () =>
    pageHead(
      "Approval Center",
      "Approve, reject, and review payment reminders with human oversight in InvoiceGuard.",
    ),
  component: ApprovalRoute,
});
function ApprovalRoute() {
  return <RemindersPage approval />;
}
