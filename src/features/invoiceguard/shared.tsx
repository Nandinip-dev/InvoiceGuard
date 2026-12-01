import { useState, type ReactNode } from "react";
import { Download, FileText, ArrowUpRight, Search, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { CreateDraftsButton } from "./integration-actions";
import { useInvoiceGuard } from "./store";
import { invoiceMoney, longDate } from "./logic";
import type { Invoice } from "./types";
export function PageHeading({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      <div className="page-heading-actions">{children}</div>
    </div>
  );
}
export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`status-badge status-${status.toLowerCase().replaceAll(" ", "-")}`}>
      {status}
    </span>
  );
}
export function Company({ invoice, email = false }: { invoice: Invoice; email?: boolean }) {
  return (
    <div className="customer-cell">
      <span className={`company-logo tone-${invoice.tone}`}>{invoice.initials}</span>
      <div>
        <span className="font-medium">{invoice.customer}</span>
        {email && <p className="mt-1 text-[10px] text-muted-foreground">{invoice.email}</p>}
      </div>
    </div>
  );
}
export function EmptyState({
  title = "No results found",
  description = "Try adjusting your filters.",
}: {
  title?: string;
  description?: string;
}) {
  return (
    <div className="empty-state">
      <FileText size={32} strokeWidth={1.5} />
      <h3>{title}</h3>
      <p className="text-xs">{description}</p>
    </div>
  );
}
export function FilterSelect({
  value,
  onChange,
  options,
  label,
  className = "filter-select",
}: {
  value: string;
  onChange: (value: string) => void;
  options: string[];
  label: string;
  className?: string;
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger aria-label={label} className={className}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {options.map((option) => (
          <SelectItem key={option} value={option}>
            {option}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
export function SearchInput({
  value,
  onChange,
  placeholder = "Search invoices or customers...",
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}) {
  return (
    <div className="filter-search">
      <Search />
      <Input
        aria-label={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
      />
    </div>
  );
}
export function exportCsv(rows: Record<string, string | number>[], filename: string) {
  if (!rows.length) {
    toast.info("No records to export.");
    return;
  }
  const columns = Object.keys(rows[0] || {});
  const escape = (value: string | number) => {
    const text = String(value);
    const formula = typeof value === "string" && /^(?:\s*[=+@-]|[\t\r\n])/u.test(text);
    return `"${formula ? "'" : ""}${text.replaceAll('"', '""')}"`;
  };
  const content = [
    columns.map(escape).join(","),
    ...rows.map((row) => columns.map((c) => escape(row[c] ?? "")).join(",")),
  ].join("\r\n");
  const url = URL.createObjectURL(
    new Blob(["\uFEFF", content], { type: "text/csv;charset=utf-8;" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
  toast.success("Your report has been exported.");
}
export function ExportButton({
  onClick,
  label = "Export",
}: {
  onClick: () => void;
  label?: string;
}) {
  return (
    <Button variant="outline" size="sm" onClick={onClick}>
      <Download size={14} />
      <span>{label}</span>
    </Button>
  );
}
export function InvoiceTable({
  invoices,
  compact = false,
}: {
  invoices: Invoice[];
  compact?: boolean;
}) {
  const [selected, setSelected] = useState<Invoice | null>(null);
  const { identity } = useInvoiceGuard();
  return (
    <>
      <div className="table-wrapper">
        <table className="invoice-table">
          <thead>
            <tr>
              <th>Invoice</th>
              <th>Customer</th>
              {!compact && <th>Invoice date</th>}
              <th>{compact ? "Overdue" : "Due date"}</th>
              <th className="text-right">Amount</th>
              <th>Status</th>
              <th>
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {invoices.map((i) => (
              <tr key={i.id}>
                <td>
                  <Button
                    variant="link"
                    className="h-auto p-0 text-[10px] font-medium"
                    onClick={() => setSelected(i)}
                  >
                    {i.reference ?? i.id}
                  </Button>
                </td>
                <td>
                  <Company invoice={i} email={!compact} />
                </td>
                {!compact && <td>{longDate(i.invoiceDate)}</td>}
                <td className={compact ? "text-destructive" : "text-muted-foreground"}>
                  {compact ? (
                    `${i.daysOverdue} days`
                  ) : (
                    <>
                      {longDate(i.dueDate)}
                      {i.daysOverdue > 0 && (
                        <p className="mt-1 text-[10px] text-destructive">
                          {i.daysOverdue} days overdue
                        </p>
                      )}
                    </>
                  )}
                </td>
                <td className="font-semibold tabular-nums">{invoiceMoney(i)}</td>
                <td>
                  <StatusBadge status={i.status} />
                </td>
                <td>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-6 w-6 text-muted-foreground"
                    aria-label={`View ${i.reference ?? i.id}`}
                    title="View invoice"
                    onClick={() => setSelected(i)}
                  >
                    <ArrowUpRight size={14} />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!invoices.length && <EmptyState />}
      </div>
      <Dialog open={!!selected} onOpenChange={(open) => !open && setSelected(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>{selected?.reference ?? selected?.id}</DialogTitle>
            <DialogDescription>
              {identity ? "Invoice details" : "Invoice details · demonstration record"}
            </DialogDescription>
          </DialogHeader>
          {selected && (
            <>
              <div className="flex items-center justify-between">
                <Company invoice={selected} email />
                <StatusBadge status={selected.status} />
              </div>
              <dl className="detail-grid">
                <div>
                  <dt>Outstanding amount</dt>
                  <dd>{invoiceMoney(selected)}</dd>
                </div>
                <div>
                  <dt>Days overdue</dt>
                  <dd>{selected.daysOverdue} days</dd>
                </div>
                <div>
                  <dt>Invoice date</dt>
                  <dd>{selected.invoiceDate}</dd>
                </div>
                <div>
                  <dt>Due date</dt>
                  <dd>{selected.dueDate}</dd>
                </div>
              </dl>
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setSelected(null)}>
                  Close
                </Button>
                <CreateDraftsButton invoice={selected} label="Create reminder" />
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
