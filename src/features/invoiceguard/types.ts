export type InvoiceStatus = "Overdue" | "Due soon" | "Paid" | "Unavailable";
export interface Invoice {
  id: string;
  reference?: string;
  source?: "odoo";
  customer: string;
  email: string;
  initials: string;
  tone: string;
  invoiceDate: string;
  dueDate: string;
  amount: number;
  currency?: string;
  daysOverdue: number;
  status: InvoiceStatus;
}
export type DraftStatus = "Pending" | "Approved" | "Rejected";
export interface Draft {
  id: string;
  invoiceId: string;
  subject: string;
  body: string;
  generatedAt: string;
  status: DraftStatus;
  reviewer?: string;
  reviewedAt?: string;
  revision?: string;
  delivery?: { status: EmailStatus; recipient: string };
}
export type EmailMode = "real" | "test";
export type EmailStatus =
  "Delivered" | "Opened" | "Bounced" | "Sent" | "Captured" | "Failed" | "Unconfirmed";
export interface EmailRecord {
  id: string;
  invoiceId: string;
  subject: string;
  body?: string;
  recipient?: string;
  sentAt: string;
  status: EmailStatus;
}
export interface AuditRecord {
  id: string;
  timestamp: string;
  user: string;
  action: string;
  resource: string;
  result: "Success" | "Warning";
}
export interface Settings {
  automaticReminders: boolean;
  requireApproval: boolean;
  reminderDays: number;
  tone: string;
  model: string;
  schedule: string;
  timezone: string;
  notifyTelegram: boolean;
  sessionTimeout: string;
}
export interface Snapshot {
  invoices: Invoice[];
  drafts: Draft[];
  emails: EmailRecord[];
  audit: AuditRecord[];
  settings: Settings;
}
