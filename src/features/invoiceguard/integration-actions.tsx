import { useState } from "react";
import { RefreshCw, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { useInvoiceGuard } from "./store";
import type { Invoice } from "./types";

export function SyncInvoicesButton() {
  const { syncInvoices } = useInvoiceGuard();
  const [busy, setBusy] = useState(false);
  if (!syncInvoices) return null;
  return (
    <Button
      variant="outline"
      size="sm"
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        try {
          const count = await syncInvoices();
          toast.success(`Synced ${count} Odoo invoices.`);
        } catch {
          toast.error("Odoo sync failed. Check the connection and try again.");
        } finally {
          setBusy(false);
        }
      }}
    >
      <RefreshCw /> {busy ? "Syncing…" : "Sync Odoo invoices"}
    </Button>
  );
}

export function CreateDraftsButton({ label, invoice }: { label: string; invoice?: Invoice }) {
  const { generate, generateConnected, identity } = useInvoiceGuard();
  const [busy, setBusy] = useState(false);
  if (identity && (!generateConnected || (invoice && invoice.source !== "odoo"))) return null;
  return (
    <Button
      size="sm"
      disabled={busy || (invoice && invoice.status !== "Overdue")}
      onClick={async () => {
        setBusy(true);
        try {
          const count = generateConnected
            ? await generateConnected(invoice?.id)
            : generate(invoice?.id);
          if (count)
            toast.success(
              `Created ${count} ${identity ? "AI" : "demo"} reminder drafts for review.`,
            );
          else toast.info("No overdue invoices are eligible for a new draft.");
        } catch {
          toast.error("Draft generation failed. Try again or check the AI integration.");
        } finally {
          setBusy(false);
        }
      }}
    >
      <Sparkles /> {busy ? "Creating drafts…" : label}
    </Button>
  );
}
