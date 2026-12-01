import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Outlet,
  ClientOnly,
  Link,
  createRootRouteWithContext,
  useRouter,
  HeadContent,
  Scripts,
} from "@tanstack/react-router";
import type { ReactNode } from "react";

import appCss from "../styles.css?url";
import { APP_NAME, APP_TITLE, APP_DESCRIPTION } from "@/features/invoiceguard/metadata";
import { Button } from "@/components/ui/button";
import { Toaster } from "@/components/ui/sonner";
import { AppShell } from "@/features/invoiceguard/shell";
import { InvoiceGuardProvider } from "@/features/invoiceguard/store";
import { ConnectedWorkspace } from "@/features/invoiceguard/connected";
import { apiConfiguration } from "@/config/api";
import { snapshotQueryOptions } from "@/services/invoiceguard";

function NotFoundComponent() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="max-w-md text-center">
        <h1 className="text-7xl font-bold text-foreground">404</h1>
        <h2 className="mt-4 text-xl font-semibold text-foreground">Page not found</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          The page you're looking for doesn't exist or has been moved.
        </p>
        <div className="mt-6">
          <Button asChild>
            <Link to="/">Go home</Link>
          </Button>
        </div>
      </div>
    </div>
  );
}

function ErrorComponent() {
  const router = useRouter();

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="max-w-md text-center">
        <h1 className="text-xl font-semibold tracking-tight text-foreground">
          This page didn't load
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Something went wrong on our end. You can try refreshing or head back home.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          <Button
            onClick={() => {
              void router.invalidate();
            }}
          >
            Try again
          </Button>
          <Button asChild variant="outline">
            <Link to="/">Go home</Link>
          </Button>
        </div>
      </div>
    </div>
  );
}

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  loader: ({ context }) =>
    apiConfiguration.connected
      ? undefined
      : context.queryClient.ensureQueryData(snapshotQueryOptions),
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      { name: "viewport", content: "width=device-width, initial-scale=1" },
      { title: APP_TITLE },
      {
        name: "description",
        content: APP_DESCRIPTION,
      },
      { name: "application-name", content: APP_NAME },
      { property: "og:title", content: APP_TITLE },
      {
        property: "og:description",
        content: APP_DESCRIPTION,
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
    links: [
      {
        rel: "stylesheet",
        href: appCss,
      },
      { rel: "icon", href: "/favicon.svg", type: "image/svg+xml" },
    ],
  }),
  shellComponent: RootShell,
  component: RootComponent,
  notFoundComponent: NotFoundComponent,
  errorComponent: ErrorComponent,
  pendingComponent: () => (
    <main className="page-status" role="status">
      Loading InvoiceGuard…
    </main>
  ),
});

function RootShell({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <HeadContent />
      </head>
      <body>
        {children}
        <Scripts />
      </body>
    </html>
  );
}

function RootComponent() {
  const { queryClient } = Route.useRouteContext();
  const workspace = (
    <AppShell>
      <Outlet />
    </AppShell>
  );

  return (
    <QueryClientProvider client={queryClient}>
      {apiConfiguration.connected ? (
        <ClientOnly
          fallback={
            <main className="page-status" role="status">
              Loading InvoiceGuard…
            </main>
          }
        >
          <ConnectedWorkspace>{workspace}</ConnectedWorkspace>
        </ClientOnly>
      ) : (
        <InvoiceGuardProvider>{workspace}</InvoiceGuardProvider>
      )}
      <Toaster position="bottom-right" />
    </QueryClientProvider>
  );
}
