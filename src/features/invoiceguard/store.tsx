import { useContext, useState, type ReactNode } from "react";
import { useSuspenseQuery } from "@tanstack/react-query";
import { snapshotQueryOptions } from "@/services/invoiceguard";
import { InvoiceGuardContext, type Store } from "./context";
import { reviewDraft } from "./logic";
export function InvoiceGuardProvider({ children }: { children: ReactNode }) {
  const { data: snapshot } = useSuspenseQuery(snapshotQueryOptions);
  const [data, setData] = useState(snapshot);
  const record = (action: string, resource: string) => ({
    id: crypto.randomUUID(),
    timestamp: new Date().toISOString(),
    user: "Alex Morgan",
    action,
    resource,
    result: "Success" as const,
  });
  const review: Store["review"] = async ({ id }, status) => {
    setData((current) => {
      const draft = current.drafts.find((d) => d.id === id);
      if (!draft || draft.status !== "Pending") return current;
      return {
        ...current,
        drafts: reviewDraft(current.drafts, id, status, "Alex Morgan", new Date().toISOString()),
        audit: [record(`${status} reminder (demo)`, draft.invoiceId), ...current.audit],
      };
    });
    return undefined;
  };
  const editDraft: Store["editDraft"] = async (id, subject, body) =>
    setData((current) => {
      if (!current.drafts.some((draft) => draft.id === id && draft.status === "Pending")) {
        return current;
      }
      return {
        ...current,
        drafts: current.drafts.map((draft) =>
          draft.id === id ? { ...draft, subject, body } : draft,
        ),
        audit: [record("Edited reminder draft (demo)", id), ...current.audit],
      };
    });
  const generate: Store["generate"] = (invoiceId) => {
    const eligible = data.invoices.filter(
      (i) =>
        i.status === "Overdue" &&
        (!invoiceId || i.id === invoiceId) &&
        !data.drafts.some((d) => d.invoiceId === i.id && d.status === "Pending"),
    );
    if (!eligible.length) return 0;
    const drafts = eligible.map((i) => ({
      id: crypto.randomUUID(),
      invoiceId: i.id,
      status: "Pending" as const,
      generatedAt: new Date().toISOString(),
      subject: `Payment reminder: ${i.id}`,
      body: `Dear ${i.customer} team,\n\nThis is a friendly reminder that invoice ${i.id} for $${i.amount.toLocaleString("en-US")} is ${i.daysOverdue} days overdue. Could you please confirm your expected payment date?\n\nIf payment has already been made, please share the payment reference. Thank you for your continued partnership.\n\nBest regards,\nAlex Morgan\nFinance Team`,
    }));
    setData((current) => {
      const pendingInvoices = new Set(
        current.drafts
          .filter((draft) => draft.status === "Pending")
          .map((draft) => draft.invoiceId),
      );
      const newDrafts = drafts.filter((draft) => !pendingInvoices.has(draft.invoiceId));
      if (!newDrafts.length) return current;
      return {
        ...current,
        drafts: [...newDrafts, ...current.drafts],
        audit: [
          record(`Created ${newDrafts.length} demonstration drafts`, "Reminders"),
          ...current.audit,
        ],
      };
    });
    return drafts.length;
  };
  const saveSettings: Store["saveSettings"] = (settings) =>
    setData((current) => ({
      ...current,
      settings,
      audit: [record("Updated settings (demo)", "Settings"), ...current.audit],
    }));
  return (
    <InvoiceGuardContext.Provider value={{ data, review, editDraft, generate, saveSettings }}>
      {children}
    </InvoiceGuardContext.Provider>
  );
}
export function useInvoiceGuard() {
  const context = useContext(InvoiceGuardContext);
  if (!context) throw new Error("InvoiceGuardProvider is required");
  return context;
}
