import { afterEach, describe, expect, it, vi } from "vitest";
import { invoiceGuardApi } from "@/api/invoiceguard";

vi.mock("@/config/api", () => ({
  apiConfiguration: { baseUrl: "https://api.example.test" },
}));

const decodeId = (payload: unknown): string => {
  if (
    typeof payload === "object" &&
    payload !== null &&
    "id" in payload &&
    typeof payload.id === "string"
  ) {
    return payload.id;
  }
  throw new Error("Invalid response shape");
};

afterEach(() => vi.unstubAllGlobals());

describe("FastAPI transport", () => {
  it("encodes a resource ID and decodes the response", async () => {
    const fetchApi = vi.fn().mockResolvedValue(Response.json({ id: "draft/1" }));
    vi.stubGlobal("fetch", fetchApi);

    await expect(invoiceGuardApi.approveReminder("draft/1", decodeId)).resolves.toBe("draft/1");
    expect(fetchApi).toHaveBeenCalledWith(
      "https://api.example.test/api/reminders/draft%2F1/approve",
      expect.objectContaining({ method: "POST", redirect: "error", credentials: "include" }),
    );
  });

  it("sends the confirmed revision and destination when approving", async () => {
    const fetchApi = vi.fn().mockResolvedValue(Response.json({ id: "d" }));
    vi.stubGlobal("fetch", fetchApi);
    const confirmation = { revision: "abc", email: "real" as const };
    await invoiceGuardApi.approveReminder("d", decodeId, "scope", confirmation);
    expect(fetchApi).toHaveBeenCalledWith(
      expect.stringContaining("/api/reminders/d/approve"),
      expect.objectContaining({ body: JSON.stringify(confirmation) }),
    );
  });

  it("keeps backend error details out of error messages", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(Response.json({ detail: "internal data" }, { status: 403 })),
    );

    await expect(invoiceGuardApi.getInvoices(decodeId)).rejects.toMatchObject({
      message: "The InvoiceGuard API rejected the request.",
      status: 403,
    });
  });

  it("reports a response that fails decoding", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({})));

    await expect(invoiceGuardApi.getSettings(decodeId)).rejects.toMatchObject({
      message: "The InvoiceGuard API returned an unexpected response.",
      status: 200,
    });
  });
});
