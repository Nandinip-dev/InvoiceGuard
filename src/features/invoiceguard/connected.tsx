import { useState, type FormEvent, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { connectedService, sessionExpired, type Identity } from "@/services/invoiceguard.connected";
import { InvoiceGuardContext, type Store } from "./context";

const sessionKey = ["invoiceguard", "session"] as const;
const workspaceKey = ["invoiceguard", "workspace"] as const;

function SignIn({ onSuccess }: { onSuccess: (identity: Identity) => void }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    const field = (name: string) => String(values.get(name) ?? "");
    setPending(true);
    setError("");
    try {
      const identity = await connectedService.signIn({
        email: field("email"),
        workspace: field("workspace"),
        password: field("password"),
      });
      form.reset();
      onSuccess(identity);
    } catch (cause) {
      setError(
        sessionExpired(cause)
          ? "Check your email, password, and workspace ID."
          : "Sign-in is unavailable. Please try again.",
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="sign-in">
      <form className="panel sign-in-card" onSubmit={submit}>
        <ShieldCheck className="brand-mark" aria-hidden="true" />
        <h1 className="text-2xl font-semibold">Sign in to InvoiceGuard</h1>
        <label className="form-label">
          Workspace ID
          <Input name="workspace" required maxLength={80} />
        </label>
        <label className="form-label">
          Email
          <Input name="email" type="email" autoComplete="username" required maxLength={254} />
        </label>
        <label className="form-label">
          Password
          <Input
            name="password"
            type="password"
            autoComplete="current-password"
            required
            maxLength={1024}
          />
        </label>
        {error && (
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
        )}
        <Button type="submit" disabled={pending}>
          {pending ? "Signing in…" : "Sign in"}
        </Button>
      </form>
    </main>
  );
}

function ConnectionProblem({ retry }: { retry: () => void }) {
  return (
    <main className="page-status">
      <div className="space-y-4 text-center">
        <p role="alert">InvoiceGuard could not load the workspace.</p>
        <Button onClick={retry}>Try again</Button>
      </div>
    </main>
  );
}

export function ConnectedWorkspace({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const session = useQuery({
    queryKey: sessionKey,
    queryFn: connectedService.getSession,
    retry: false,
  });
  const identity = session.data;
  const workspace = useQuery({
    queryKey: [...workspaceKey, identity?.sessionScope],
    queryFn: () => connectedService.getSnapshot(identity!.sessionScope),
    enabled: Boolean(identity),
    retry: false,
  });

  function clearSession() {
    if (client.getQueryData<Identity | null>(sessionKey)?.sessionScope !== identity?.sessionScope) {
      return;
    }
    client.setQueryData(sessionKey, null);
    client.removeQueries({ queryKey: workspaceKey });
  }

  if (session.isError) return <ConnectionProblem retry={() => void session.refetch()} />;
  if (identity === null || sessionExpired(workspace.error)) {
    return (
      <SignIn
        onSuccess={(user) => {
          client.removeQueries({ queryKey: workspaceKey });
          client.setQueryData(sessionKey, user);
        }}
      />
    );
  }
  if (workspace.isError) return <ConnectionProblem retry={() => void workspace.refetch()} />;
  if (!identity || !workspace.data) {
    return (
      <main className="page-status" role="status">
        Loading workspace…
      </main>
    );
  }

  async function change<T>(operation: () => Promise<T>): Promise<T> {
    try {
      const result = await operation();
      await workspace.refetch();
      return result;
    } catch (error) {
      if (sessionExpired(error)) clearSession();
      else void workspace.refetch();
      throw error;
    }
  }

  const store: Store = {
    identity,
    data: workspace.data,
    signOut: async () => {
      try {
        await connectedService.signOut(identity.sessionScope);
      } catch (error) {
        if (!sessionExpired(error)) throw error;
      }
      await client.cancelQueries({ queryKey: sessionKey });
      clearSession();
    },
    review: async (draft, status) => {
      const email = workspace.data.capabilities?.email;
      const reviewed = await change(() =>
        status === "Rejected"
          ? connectedService.reject(identity.sessionScope, draft.id)
          : connectedService.approve(
              identity.sessionScope,
              draft.id,
              email ? { revision: draft.revision ?? "", email } : undefined,
            ),
      );
      return reviewed.delivery?.status;
    },
    editDraft: async (id, subject, body) => {
      await change(() => connectedService.editDraft(identity.sessionScope, id, subject, body));
    },
    ...(workspace.data.capabilities && { capabilities: workspace.data.capabilities }),
    ...(workspace.data.capabilities?.odoo &&
      identity.role === "admin" && {
        syncInvoices: async () =>
          (await change(() => connectedService.syncInvoices(identity.sessionScope))).count,
      }),
    ...(workspace.data.capabilities?.drafting &&
      identity.role !== "viewer" && {
        generateConnected: async (invoiceId?: string) =>
          (await change(() => connectedService.generateDrafts(identity.sessionScope, invoiceId)))
            .count,
      }),
    generate: () => 0,
    saveSettings: () => undefined,
  };
  return <InvoiceGuardContext.Provider value={store}>{children}</InvoiceGuardContext.Provider>;
}
