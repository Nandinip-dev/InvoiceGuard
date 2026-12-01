import { useState } from "react";
import { ExternalLink, Mail, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useInvoiceGuard } from "./store";
import {
  Company,
  EmptyState,
  ExportButton,
  FilterSelect,
  PageHeading,
  SearchInput,
  StatusBadge,
  exportCsv,
} from "./shared";
import { invoiceLabel, timestampLabel } from "./logic";
import type { EmailRecord, EmailStatus } from "./types";
const connectedCards: { label: string; statuses: EmailStatus[]; tone: string }[] = [
  { label: "Sent", statuses: ["Sent"], tone: "teal" },
  { label: "Captured in test inbox", statuses: ["Captured"], tone: "blue" },
  { label: "Failed or unconfirmed", statuses: ["Failed", "Unconfirmed"], tone: "rose" },
];
const demoCards: typeof connectedCards = [
  { label: "Delivered", statuses: ["Delivered", "Opened"], tone: "teal" },
  { label: "Opened", statuses: ["Opened"], tone: "blue" },
  { label: "Bounced", statuses: ["Bounced"], tone: "rose" },
];
export function EmailHistoryPage() {
  const { data, identity } = useInvoiceGuard();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("All statuses");
  const [selected, setSelected] = useState<EmailRecord | null>(null);
  const emails = data.emails.filter(
    (e) =>
      (status === "All statuses" || e.status === status) &&
      `${e.invoiceId} ${invoiceLabel(data.invoices, e.invoiceId)} ${e.subject} ${data.invoices.find((i) => i.id === e.invoiceId)?.customer}`
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  return (
    <>
      <PageHeading
        title="Email History"
        subtitle="A complete record of your payment reminder conversations."
      >
        <ExportButton
          onClick={() =>
            exportCsv(
              emails.map((e) => ({
                Invoice: invoiceLabel(data.invoices, e.invoiceId),
                Subject: e.subject,
                Status: e.status,
                Timestamp: e.sentAt,
              })),
              "invoiceguard-email-history.csv",
            )
          }
        />
      </PageHeading>
      <div className="mb-6 grid grid-cols-3 gap-4">
        {(identity ? connectedCards : demoCards).map((m) => (
          <div className="kpi-card" key={m.label}>
            <div className="kpi-title">
              {m.label}
              <span className={`kpi-icon tone-${m.tone}`}>
                <Mail size={15} />
              </span>
            </div>
            <p className="kpi-value">
              {data.emails.filter((e) => m.statuses.includes(e.status)).length}
            </p>
            <p className="text-[10px] text-muted-foreground">
              {identity ? "Workspace delivery records" : "Sample historical records"}
            </p>
          </div>
        ))}
      </div>
      <section className="panel">
        <div className="filter-bar">
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search emails, customers, or invoices..."
          />
          <FilterSelect
            value={status}
            onChange={setStatus}
            options={
              identity
                ? ["All statuses", "Sent", "Captured", "Failed", "Unconfirmed"]
                : ["All statuses", "Delivered", "Opened", "Bounced"]
            }
            label="Delivery status"
          />
        </div>
        <div className="table-wrapper">
          <table className="invoice-table">
            <thead>
              <tr>
                <th>Customer</th>
                <th>Subject</th>
                <th>Invoice</th>
                <th>{identity ? "Recorded at (UTC)" : "Sent at (UTC)"}</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {emails.map((e) => {
                const invoice = data.invoices.find((i) => i.id === e.invoiceId);
                return (
                  <tr key={e.id}>
                    <td>{invoice && <Company invoice={invoice} />}</td>
                    <td>
                      <Button
                        variant="link"
                        className="h-auto max-w-64 justify-start overflow-hidden p-0 text-left text-xs"
                        onClick={() => setSelected(e)}
                      >
                        <span className="truncate">{e.subject}</span>
                      </Button>
                    </td>
                    <td>{invoiceLabel(data.invoices, e.invoiceId)}</td>
                    <td className="text-muted-foreground">{timestampLabel(e.sentAt)}</td>
                    <td>
                      <StatusBadge status={e.status} />
                    </td>
                    <td>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7"
                        title="View email"
                        aria-label={`View email ${e.id}`}
                        onClick={() => setSelected(e)}
                      >
                        <ExternalLink size={13} />
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {!emails.length && <EmptyState />}
        </div>
        <div className="table-footer">
          <span>{emails.length} email records</span>
          <span>
            {identity
              ? "Reminders approved in InvoiceGuard or Telegram"
              : "Demo history · No live delivery tracking"}
          </span>
        </div>
      </section>
      <Dialog open={!!selected} onOpenChange={(o) => !o && setSelected(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Email details</DialogTitle>
            <DialogDescription>
              {selected && invoiceLabel(data.invoices, selected.invoiceId)} ·{" "}
              {identity ? "Reminder email" : "Sample historical email"}
            </DialogDescription>
          </DialogHeader>
          {selected && (
            <>
              <StatusBadge status={selected.status} />
              <dl className="detail-grid">
                <div>
                  <dt>Recipient</dt>
                  <dd className="break-all">
                    {selected.recipient ??
                      data.invoices.find((i) => i.id === selected.invoiceId)?.email}
                  </dd>
                </div>
                <div>
                  <dt>{identity ? "Recorded at (UTC)" : "Sent at (UTC)"}</dt>
                  <dd>{timestampLabel(selected.sentAt)}</dd>
                </div>
              </dl>
              <h3 className="text-sm font-semibold">{selected.subject}</h3>
              <p className="email-body rounded-md border bg-background p-4">
                {selected.body ??
                  (identity
                    ? "Message content is unavailable."
                    : `Dear ${data.invoices.find((i) => i.id === selected.invoiceId)?.customer} team,\n\nThis is a friendly reminder about your outstanding invoice ${selected.invoiceId}. Please let us know when we can expect payment.\n\nThank you for your continued partnership.\nAlex Morgan · Finance Team`)}
              </p>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
export function AuditLogsPage() {
  const { data, identity } = useInvoiceGuard();
  const [search, setSearch] = useState("");
  const [result, setResult] = useState("All results");
  const records = data.audit.filter(
    (a) =>
      (result === "All results" || a.result === result) &&
      `${a.user} ${a.action} ${a.resource}`.toLowerCase().includes(search.toLowerCase()),
  );
  return (
    <>
      <PageHeading
        title="Audit Logs"
        subtitle="A transparent trail of every action in your workspace."
      >
        <ExportButton
          onClick={() =>
            exportCsv(
              records.map((a) => ({
                Timestamp: a.timestamp,
                User: a.user,
                Action: a.action,
                Resource: a.resource,
                Result: a.result,
              })),
              "invoiceguard-audit.csv",
            )
          }
        />
      </PageHeading>
      <section className="panel">
        <div className="filter-bar">
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search actions, users, or resources..."
          />
          <FilterSelect
            value={result}
            onChange={setResult}
            options={["All results", "Success", "Warning"]}
            label="Execution result"
          />
        </div>
        <div className="table-wrapper">
          <table className="invoice-table">
            <thead>
              <tr>
                <th>Timestamp (UTC)</th>
                <th>User / Agent</th>
                <th>Action</th>
                <th>Resource</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {records.map((a) => (
                <tr key={a.id}>
                  <td className="text-muted-foreground">{timestampLabel(a.timestamp)}</td>
                  <td>
                    <span className="flex items-center gap-2">
                      <span className="avatar h-6 w-6 text-[8px]">
                        {a.user
                          .split(" ")
                          .map((w) => w[0])
                          .join("")
                          .slice(0, 2)}
                      </span>
                      {a.user}
                    </span>
                  </td>
                  <td className="font-medium">{a.action}</td>
                  <td className="text-muted-foreground">{a.resource}</td>
                  <td>
                    <StatusBadge status={a.result} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!records.length && <EmptyState />}
        </div>
        <div className="table-footer">
          <span>{records.length} events</span>
          <span className="flex items-center gap-1">
            <ShieldCheck size={12} />
            {identity ? "Workspace audit trail" : "Demonstration audit trail"}
          </span>
        </div>
      </section>
    </>
  );
}
