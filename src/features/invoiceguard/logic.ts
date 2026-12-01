import type { Draft, EmailRecord, Invoice } from "./types";
export function filterInvoices(
  invoices: Invoice[],
  filters: {
    search: string;
    status: string;
    customer: string;
    minAmount: string;
    dueBefore: string;
  },
) {
  return invoices.filter(
    (i) =>
      `${i.id} ${i.reference ?? ""} ${i.customer}`
        .toLowerCase()
        .includes(filters.search.toLowerCase()) &&
      (filters.status === "All statuses" || i.status === filters.status) &&
      (filters.customer === "All customers" || i.customer === filters.customer) &&
      (!filters.minAmount || i.amount >= Number(filters.minAmount)) &&
      (!filters.dueBefore || i.dueDate <= filters.dueBefore),
  );
}
export function reviewDraft(
  drafts: Draft[],
  id: string,
  status: "Approved" | "Rejected",
  reviewer: string,
  timestamp: string,
): Draft[] {
  return drafts.map((draft) =>
    draft.id === id && draft.status === "Pending"
      ? { ...draft, status, reviewer, reviewedAt: timestamp }
      : draft,
  );
}
export const invoiceLabel = (invoices: Invoice[], id: string) =>
  invoices.find((invoice) => invoice.id === id)?.reference ?? id;
export const barWidth = (amount: number, total: number) =>
  total > 0 ? Math.min(100, (amount / total) * 100) : 0;
export const customerCount = (invoices: Invoice[]) =>
  new Set(invoices.map((invoice) => invoice.customer)).size;
export const sentCount = (emails: EmailRecord[]) =>
  emails.filter((email) => ["Sent", "Delivered", "Opened"].includes(email.status)).length;
export const currencyOf = (invoice: Invoice) => invoice.currency ?? "USD";
export const money = (value: number, currency = "USD") => {
  // Intl throws on a malformed code, and a bad record must not break the page.
  if (!/^[A-Z]{3}$/u.test(currency)) return `${value.toLocaleString("en-US")} ${currency}`;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(value);
};
export const invoiceMoney = (invoice: Invoice) => money(invoice.amount, currencyOf(invoice));
/** Currencies are listed separately: adding different ones together would be wrong. */
export const totalMoney = (invoices: Invoice[], emptyCurrency = "USD") => {
  const totals = new Map<string, number>();
  for (const invoice of invoices) {
    const currency = currencyOf(invoice);
    totals.set(currency, (totals.get(currency) ?? 0) + invoice.amount);
  }
  if (!totals.size) return money(0, emptyCurrency);
  return [...totals]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([currency, total]) => money(total, currency))
    .join(" + ");
};
export const mixedCurrencies = (invoices: Invoice[]) => new Set(invoices.map(currencyOf)).size > 1;
export const currencyNote = (invoices: Invoice[]) => {
  const currencies = [...new Set(invoices.map(currencyOf))];
  return currencies.length > 1
    ? "Amounts in each invoice’s currency"
    : `Amounts in ${currencies[0] ?? "USD"}`;
};
export const shortDate = (value: string) =>
  new Date(value).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
export const longDate = (value: string) =>
  new Date(value).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
export const timestampLabel = (value: string) =>
  new Date(value).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });
