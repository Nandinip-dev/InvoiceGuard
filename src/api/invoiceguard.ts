import { apiConfiguration } from "@/config/api";

type Decode<ResponseData> = (value: unknown) => ResponseData;
type Method = "GET" | "POST" | "PATCH";

export class InvoiceGuardApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = "InvoiceGuardApiError";
  }
}

async function request<ResponseData>(
  method: Method,
  path: string,
  decode: Decode<ResponseData>,
  body?: unknown,
  sessionScope?: string,
): Promise<ResponseData> {
  if (!apiConfiguration.baseUrl) {
    throw new InvoiceGuardApiError("The InvoiceGuard API address is missing or invalid.");
  }

  let response: Response;
  try {
    const baseUrl = apiConfiguration.baseUrl === "/" ? "" : apiConfiguration.baseUrl;
    response = await fetch(`${baseUrl}${path}`, {
      method,
      redirect: "error",
      cache: "no-store",
      credentials: "include",
      headers: {
        Accept: "application/json",
        ...(sessionScope ? { "X-InvoiceGuard-Session": sessionScope } : {}),
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
  } catch {
    throw new InvoiceGuardApiError("InvoiceGuard could not connect to the API.");
  }

  if (!response.ok) {
    throw new InvoiceGuardApiError("The InvoiceGuard API rejected the request.", response.status);
  }

  try {
    const payload: unknown = response.status === 204 ? undefined : await response.json();
    return decode(payload);
  } catch {
    throw new InvoiceGuardApiError(
      "The InvoiceGuard API returned an unexpected response.",
      response.status,
    );
  }
}

function resourceId(id: string) {
  if (!id.trim() || id === "." || id === "..") {
    throw new InvoiceGuardApiError("The resource identifier is invalid.");
  }
  return encodeURIComponent(id);
}

export const invoiceGuardApi = {
  getSession: <T>(decode: Decode<T>) => request("GET", "/api/session", decode),
  signIn: <T>(
    credentials: { email: string; workspace: string; password: string },
    decode: Decode<T>,
  ) => request("POST", "/api/session", decode, credentials),
  signOut: (sessionScope: string) =>
    request("POST", "/api/session/logout", () => undefined, undefined, sessionScope),
  getDashboard: <T>(decode: Decode<T>, sessionScope?: string) =>
    request("GET", "/api/dashboard", decode, undefined, sessionScope),
  getInvoices: <T>(decode: Decode<T>) => request("GET", "/api/invoices", decode),
  syncInvoices: <T>(decode: Decode<T>, scope: string) =>
    request("POST", "/api/invoices/sync", decode, undefined, scope),
  generateDrafts: <T>(decode: Decode<T>, scope: string, invoiceId?: string) =>
    request("POST", "/api/reminders/generate", decode, { invoiceId }, scope),
  getInvoice: <T>(id: string, decode: Decode<T>) =>
    request("GET", `/api/invoices/${resourceId(id)}`, decode),
  getReminders: <T>(decode: Decode<T>) => request("GET", "/api/reminders", decode),
  approveReminder: <T>(
    id: string,
    decode: Decode<T>,
    sessionScope?: string,
    confirmation?: { revision: string; email: "real" | "test" },
  ) =>
    request("POST", `/api/reminders/${resourceId(id)}/approve`, decode, confirmation, sessionScope),
  rejectReminder: <T>(id: string, decode: Decode<T>, sessionScope?: string) =>
    request("POST", `/api/reminders/${resourceId(id)}/reject`, decode, undefined, sessionScope),
  updateReminder: <T>(id: string, payload: unknown, decode: Decode<T>, sessionScope?: string) =>
    request("PATCH", `/api/reminders/${resourceId(id)}`, decode, payload, sessionScope),
  getAuditLogs: <T>(decode: Decode<T>) => request("GET", "/api/audit-logs", decode),
  getIntegrations: <T>(decode: Decode<T>) => request("GET", "/api/integrations", decode),
  getSettings: <T>(decode: Decode<T>) => request("GET", "/api/settings", decode),
};
