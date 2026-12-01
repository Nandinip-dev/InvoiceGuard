import { describe, expect, it } from "vitest";
import { invoiceGuardService } from "@/services/invoiceguard";
import { initialSnapshot } from "@/services/invoiceguard.fixtures";
import {
  barWidth,
  currencyNote,
  customerCount,
  filterInvoices,
  invoiceLabel,
  invoiceMoney,
  longDate,
  money,
  reviewDraft,
  sentCount,
  totalMoney,
} from "@/features/invoiceguard/logic";
const defaults = {
  search: "",
  status: "All statuses",
  customer: "All customers",
  minAmount: "",
  dueBefore: "",
};
describe("Invoice filters", () => {
  it("limits results to overdue invoices", () => {
    const invoices = filterInvoices(initialSnapshot.invoices, { ...defaults, status: "Overdue" });
    expect(invoices).toHaveLength(8);
    expect(invoices.every((i) => i.daysOverdue > 0)).toBe(true);
  });
  it("filters by customer", () => {
    expect(
      filterInvoices(initialSnapshot.invoices, { ...defaults, customer: "Acme Corporation" }).map(
        (i) => i.id,
      ),
    ).toEqual(["INV-2026-0482"]);
  });
  it("filters by due date", () => {
    expect(
      filterInvoices(initialSnapshot.invoices, { ...defaults, dueBefore: "2026-09-30" }).map(
        (i) => i.id,
      ),
    ).toEqual(["INV-2026-0451"]);
  });
  it("filters by amount", () => {
    expect(
      filterInvoices(initialSnapshot.invoices, { ...defaults, minAmount: "20000" }).map(
        (i) => i.amount,
      ),
    ).toEqual([22000]);
  });
});
describe("Receivables summaries", () => {
  const invoice = initialSnapshot.invoices[0]!;
  it("draws no bar when nothing is outstanding", () => {
    expect(barWidth(0, 0)).toBe(0);
    expect(barWidth(25, 100)).toBe(25);
  });
  it("counts customers rather than invoices", () => {
    expect(customerCount([invoice, { ...invoice, id: "another" }])).toBe(1);
  });
  it("prefers the invoice reference and shows the real year", () => {
    expect(invoiceLabel([{ ...invoice, id: "ODOO-1", reference: "INV/1" }], "ODOO-1")).toBe(
      "INV/1",
    );
    expect(invoiceLabel([], "ODOO-1")).toBe("ODOO-1");
    expect(longDate("2025-12-31")).toBe("Dec 31, 2025");
  });
  it("shows each invoice in its own currency", () => {
    expect(invoiceMoney({ ...invoice, amount: 50000, currency: "INR" })).toBe("₹50,000");
    expect(invoiceMoney({ ...invoice, amount: 1200 })).toBe("$1,200");
    expect(money(5, "bad code")).toBe("5 bad code");
  });
  it("never adds different currencies together", () => {
    const rupees = { ...invoice, amount: 50000, currency: "INR" };
    const dollars = { ...invoice, amount: 1200, currency: "USD" };
    expect(totalMoney([rupees, dollars, rupees])).toBe("₹100,000 + $1,200");
    expect(totalMoney([])).toBe("$0");
    expect(totalMoney([], "INR")).toBe("₹0");
    expect(currencyNote([rupees])).toBe("Amounts in INR");
    expect(currencyNote([rupees, dollars])).toBe("Amounts in each invoice’s currency");
  });
  it("does not count captured or failed email as sent", () => {
    const base = { id: "1", invoiceId: "1", subject: "", sentAt: "" };
    expect(
      sentCount([
        { ...base, status: "Sent" },
        { ...base, status: "Captured" },
        { ...base, status: "Failed" },
        { ...base, status: "Unconfirmed" },
      ]),
    ).toBe(1);
  });
});
describe("Human review", () => {
  it("marks a draft approved and records the reviewer", () => {
    const reviewed = reviewDraft(
      initialSnapshot.drafts,
      "DR-101",
      "Approved",
      "Alex Morgan",
      "2026-11-30T09:00:00Z",
    );
    expect(reviewed.find((d) => d.id === "DR-101")).toMatchObject({
      status: "Approved",
      reviewer: "Alex Morgan",
      reviewedAt: "2026-11-30T09:00:00Z",
    });
    expect(initialSnapshot.drafts.find((d) => d.id === "DR-101")?.status).toBe("Pending");
  });
  it("marks a rejected draft with reviewer information", () => {
    expect(
      reviewDraft(
        initialSnapshot.drafts,
        "DR-102",
        "Rejected",
        "Alex Morgan",
        "2026-11-30T09:00:00Z",
      ).find((d) => d.id === "DR-102"),
    ).toMatchObject({ status: "Rejected", reviewer: "Alex Morgan" });
  });
  it("does not override a completed review", () => {
    const approved = reviewDraft(
      initialSnapshot.drafts,
      "DR-101",
      "Approved",
      "Alex Morgan",
      "2026-11-30T09:00:00Z",
    );
    expect(
      reviewDraft(approved, "DR-101", "Rejected", "Other reviewer", "2026-11-30T10:00:00Z").find(
        (d) => d.id === "DR-101",
      )?.status,
    ).toBe("Approved");
  });
  it("requires human approval by default", () => {
    expect(initialSnapshot.settings.requireApproval).toBe(true);
  });
});
describe("Demonstration service", () => {
  it("returns isolated data without calling an integration", async () => {
    const first = await invoiceGuardService.getSnapshot();
    first.invoices.splice(0);
    const second = await invoiceGuardService.getSnapshot();
    expect(second.invoices).toHaveLength(10);
    expect(second.invoices.reduce((sum, i) => sum + i.amount, 0)).toBe(124580);
  });
});
