import { QueryClient } from "@tanstack/react-query";
import { createRouter, rootRouteId } from "@tanstack/react-router";
import { describe, expect, it } from "vitest";

import { routeTree } from "@/routeTree.gen";

describe("App routing", () => {
  it.each([
    "/",
    "/invoices",
    "/reminders",
    "/approvals",
    "/email-history",
    "/audit-logs",
    "/integrations",
    "/settings",
  ])("matches the registered route for %s", (path) => {
    const router = createRouter({ routeTree, context: { queryClient: new QueryClient() } });

    const matches = router.matchRoutes(path);

    expect(matches.at(-1)?.routeId).toBe(path);
    expect(matches[0]?.routeId).toBe(rootRouteId);
  });
});
