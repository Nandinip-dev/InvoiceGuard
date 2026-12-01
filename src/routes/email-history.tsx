import { createFileRoute } from "@tanstack/react-router";
import { EmailHistoryPage } from "@/features/invoiceguard/history";
import { pageHead } from "@/features/invoiceguard/metadata";
export const Route = createFileRoute("/email-history")({
  head: () =>
    pageHead(
      "Email History",
      "Track payment reminder emails and historical delivery status in InvoiceGuard.",
    ),
  component: EmailHistoryPage,
});
