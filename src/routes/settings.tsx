import { createFileRoute } from "@tanstack/react-router";
import { SettingsPage } from "@/features/invoiceguard/settings";
import { pageHead } from "@/features/invoiceguard/metadata";
export const Route = createFileRoute("/settings")({
  head: () =>
    pageHead(
      "Settings",
      "Configure InvoiceGuard reminders, approval preferences, AI generation, schedules, and security.",
    ),
  component: SettingsPage,
});
