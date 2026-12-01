import { createContext } from "react";
import type { Identity } from "@/services/invoiceguard.connected";
import type { Draft, EmailMode, EmailStatus, Settings, Snapshot } from "./types";

export interface Store {
  data: Snapshot;
  identity?: Identity;
  signOut?: () => Promise<void>;
  review: (draft: Draft, status: "Approved" | "Rejected") => Promise<EmailStatus | undefined>;
  editDraft: (id: string, subject: string, body: string) => Promise<void>;
  generate: (invoiceId?: string) => number;
  generateConnected?: (invoiceId?: string) => Promise<number>;
  syncInvoices?: () => Promise<number>;
  capabilities?: { odoo: boolean; drafting: boolean; email: EmailMode | null };
  saveSettings: (settings: Settings) => void;
}

export const InvoiceGuardContext = createContext<Store | null>(null);
