import { useState } from "react";
import {
  Building2,
  Check,
  ChevronRight,
  Info,
  Mail,
  Plug,
  Send,
  Settings2,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { PageHeading } from "./shared";
import { apiConfiguration } from "@/config/api";
import { useInvoiceGuard } from "./store";
import { SyncInvoicesButton } from "./integration-actions";
const integrations = [
  {
    name: "Odoo ERP",
    category: "Accounting & invoicing",
    description: "Bring your customer accounts, invoices, and payment status together.",
    icon: Building2,
    tone: "violet",
    requirements: [
      "Odoo instance URL",
      "Database name and service account",
      "Server-side API credentials",
    ],
  },
  {
    name: "Google Gemini",
    category: "AI generation",
    description: "Prepare contextual, professional payment reminders for every customer.",
    icon: Sparkles,
    tone: "blue",
    requirements: [
      "Gemini API credentials stored on the backend",
      "Model and generation configuration",
      "Approved server-side AI adapter",
    ],
  },
  {
    name: "Telegram Bot",
    category: "Team notifications",
    description: "Keep your finance team informed of new drafts and approval requests.",
    icon: Send,
    tone: "teal",
    requirements: [
      "Telegram bot token stored on the backend",
      "Approved team chat ID",
      "Notification webhook",
    ],
  },
  {
    name: "Mailpit",
    category: "Email delivery & testing",
    description: "Preview and test reminder emails safely before enabling delivery.",
    icon: Mail,
    tone: "amber",
    requirements: [
      "Mailpit server address",
      "SMTP connection settings",
      "Backend delivery adapter",
    ],
  },
];
export function IntegrationsPage() {
  const [selected, setSelected] = useState<(typeof integrations)[number] | null>(null);
  const { capabilities } = useInvoiceGuard();
  const configured = (name: string) =>
    (name === "Odoo ERP" && capabilities?.odoo) ||
    (name === "Google Gemini" && capabilities?.drafting);
  return (
    <>
      <PageHeading title="Integrations" subtitle="Your finance stack, working together.">
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Plug size={14} />
          {integrations.filter((integration) => configured(integration.name)).length} of 4
          configured
        </span>
      </PageHeading>
      <div className="info-band">
        <Info size={18} className="mt-0.5 shrink-0" />
        <p>Integration settings and credentials are managed on the backend.</p>
      </div>
      <div className="integration-grid">
        {integrations.map((i) => (
          <article key={i.name} className="panel integration-card">
            <div className="flex items-start justify-between">
              <span className={`integration-logo tone-${i.tone}`}>
                <i.icon size={24} strokeWidth={1.6} />
              </span>
              <span className="flex items-center gap-1.5 rounded-md bg-muted px-2 py-1 text-[10px] text-muted-foreground">
                <span className="health-dot" />
                {configured(i.name) ? "Configured" : "Not configured"}
              </span>
            </div>
            <h2 className="mt-5 text-base font-semibold">{i.name}</h2>
            <p className="mt-1 text-[10px] text-muted-foreground">{i.category}</p>
            <p className="mt-4 max-w-md text-xs leading-7 text-muted-foreground">{i.description}</p>
            <div className="integration-detail">
              {i.name === "Odoo ERP" && <SyncInvoicesButton />}
              <Button variant="outline" size="sm" onClick={() => setSelected(i)}>
                <Settings2 size={13} />
                Setup details
                <ChevronRight size={12} />
              </Button>
            </div>
          </article>
        ))}
      </div>
      <section className="mt-6 border-t pt-6">
        <h2 className="text-sm font-semibold">Backend connection</h2>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-xs">
          <span className="text-muted-foreground">FastAPI endpoint</span>
          <span className="rounded-md border bg-card px-3 py-2 font-mono text-[11px]">
            {apiConfiguration.baseUrl || "Not configured"}
          </span>
        </div>
        <p className="mt-3 text-[11px] text-muted-foreground">
          {apiConfiguration.connected
            ? "InvoiceGuard uses this API for workspace access and reminder reviews."
            : "No connection requests are made in demonstration mode."}
        </p>
      </section>
      <Dialog open={!!selected} onOpenChange={(o) => !o && setSelected(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{selected?.name} setup</DialogTitle>
            <DialogDescription>
              {selected && configured(selected.name)
                ? "This integration is configured for this workspace."
                : "This integration is not configured for this workspace."}
            </DialogDescription>
          </DialogHeader>
          <p className="text-xs leading-6 text-muted-foreground">
            To enable this integration, your backend must provide:
          </p>
          <ul className="space-y-3">
            {selected?.requirements.map((r) => (
              <li key={r} className="flex items-center gap-2 text-xs">
                <Check size={13} className="text-primary" />
                {r}
              </li>
            ))}
          </ul>
          <div className="rounded-md border bg-background p-4 text-xs leading-6 text-muted-foreground">
            API keys and credentials must stay on the server. There is no credential form or
            simulated connection in this demo.
          </div>
          <Button variant="outline" onClick={() => setSelected(null)}>
            Done
          </Button>
        </DialogContent>
      </Dialog>
    </>
  );
}
