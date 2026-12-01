import { z } from "zod";
import { invoiceGuardApi, InvoiceGuardApiError } from "@/api/invoiceguard";
import type { EmailMode } from "@/features/invoiceguard/types";

const identity = z.object({
  email: z.string(),
  name: z.string(),
  workspace: z.string(),
  workspaceName: z.string(),
  role: z.enum(["admin", "reviewer", "viewer"]),
  sessionScope: z.string(),
});

const emailStatus = z.enum([
  "Delivered",
  "Opened",
  "Bounced",
  "Sent",
  "Captured",
  "Failed",
  "Unconfirmed",
]);

const draft = z
  .object({
    id: z.string(),
    invoiceId: z.string(),
    subject: z.string(),
    body: z.string(),
    generatedAt: z.string(),
    status: z.enum(["Pending", "Approved", "Rejected"]),
    reviewer: z.string().optional(),
    reviewedAt: z.string().optional(),
    revision: z.string().optional(),
    delivery: z.object({ status: emailStatus, recipient: z.string() }).optional(),
  })
  .transform(({ reviewer, reviewedAt, revision, delivery, ...record }) => ({
    ...record,
    ...(revision === undefined ? {} : { revision }),
    ...(delivery === undefined ? {} : { delivery }),
    ...(reviewer === undefined ? {} : { reviewer }),
    ...(reviewedAt === undefined ? {} : { reviewedAt }),
  }));

const snapshot = z.object({
  invoices: z.array(
    z
      .object({
        id: z.string(),
        customer: z.string(),
        email: z.string(),
        initials: z.string(),
        tone: z.string(),
        invoiceDate: z.string(),
        dueDate: z.string(),
        amount: z.number(),
        daysOverdue: z.number(),
        status: z.enum(["Overdue", "Due soon", "Paid", "Unavailable"]),
        reference: z.string().optional(),
        source: z.literal("odoo").optional(),
        currency: z.string().optional(),
      })
      .transform(({ reference, source, currency, ...invoice }) => ({
        ...invoice,
        ...(reference === undefined ? {} : { reference }),
        ...(source === undefined ? {} : { source }),
        ...(currency === undefined ? {} : { currency }),
      })),
  ),
  drafts: z.array(draft),
  emails: z.array(
    z
      .object({
        id: z.string(),
        invoiceId: z.string(),
        subject: z.string(),
        body: z.string().optional(),
        recipient: z.string().optional(),
        sentAt: z.string(),
        status: emailStatus,
      })
      .transform(({ body, recipient, ...email }) => ({
        ...email,
        ...(body === undefined ? {} : { body }),
        ...(recipient === undefined ? {} : { recipient }),
      })),
  ),
  audit: z.array(
    z.object({
      id: z.string(),
      timestamp: z.string(),
      user: z.string(),
      action: z.string(),
      resource: z.string(),
      result: z.enum(["Success", "Warning"]),
    }),
  ),
  settings: z.object({
    automaticReminders: z.boolean(),
    requireApproval: z.boolean(),
    reminderDays: z.number(),
    tone: z.string(),
    model: z.string(),
    schedule: z.string(),
    timezone: z.string(),
    notifyTelegram: z.boolean(),
    sessionTimeout: z.string(),
  }),
  capabilities: z
    .object({
      odoo: z.boolean(),
      drafting: z.boolean(),
      email: z.enum(["real", "test"]).nullable().default(null),
    })
    .optional(),
});

const count = z.object({ count: z.number().int().nonnegative() }).parse;
export type Identity = z.infer<typeof identity>;
export const sessionExpired = (error: unknown) =>
  error instanceof InvoiceGuardApiError && error.status === 401;

export const reviewConflict = (error: unknown) =>
  error instanceof InvoiceGuardApiError && error.status === 409;

export const connectedService = {
  async getSession() {
    try {
      return await invoiceGuardApi.getSession(identity.parse);
    } catch (error) {
      if (sessionExpired(error)) return null;
      throw error;
    }
  },
  signIn: (credentials: { email: string; workspace: string; password: string }) =>
    invoiceGuardApi.signIn(credentials, identity.parse),
  signOut: invoiceGuardApi.signOut,
  getSnapshot: (scope: string) => invoiceGuardApi.getDashboard(snapshot.parse, scope),
  syncInvoices: (scope: string) => invoiceGuardApi.syncInvoices(count, scope),
  generateDrafts: (scope: string, invoiceId?: string) =>
    invoiceGuardApi.generateDrafts(count, scope, invoiceId),
  editDraft: (scope: string, id: string, subject: string, body: string) =>
    invoiceGuardApi.updateReminder(id, { subject, body }, draft.parse, scope),
  // With a confirmation, approving also sends the email. Without one it only records the decision.
  approve: (scope: string, id: string, confirmation?: { revision: string; email: EmailMode }) =>
    invoiceGuardApi.approveReminder(id, draft.parse, scope, confirmation),
  reject: (scope: string, id: string) => invoiceGuardApi.rejectReminder(id, draft.parse, scope),
};
