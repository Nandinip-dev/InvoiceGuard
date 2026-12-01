import type { Snapshot } from "@/features/invoiceguard/types";
import { initialSnapshot } from "./invoiceguard.fixtures";

export const invoiceGuardService = {
  // This adapter is deliberately isolated; replace with authenticated FastAPI calls when available.
  async getSnapshot(): Promise<Snapshot> {
    return structuredClone(initialSnapshot);
  },
};
export const snapshotQueryOptions = {
  queryKey: ["invoiceguard", "snapshot"],
  queryFn: invoiceGuardService.getSnapshot,
  staleTime: Infinity,
};
