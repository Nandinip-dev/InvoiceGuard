import { createFileRoute } from "@tanstack/react-router";
import { RemindersPage } from "@/features/invoiceguard/reminders";
import { pageHead } from "@/features/invoiceguard/metadata";
export const Route = createFileRoute("/reminders")({
  head: () =>
    pageHead("AI Reminders", "Review and edit contextual payment reminder drafts in InvoiceGuard."),
  component: RemindersPage,
});
