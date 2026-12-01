import { createFileRoute } from "@tanstack/react-router";
import { OverviewPage } from "@/features/invoiceguard/overview";
import { APP_DESCRIPTION, pageHead } from "@/features/invoiceguard/metadata";

export const Route = createFileRoute("/")({
  head: () => pageHead(undefined, APP_DESCRIPTION),
  component: OverviewPage,
});
