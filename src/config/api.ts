interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
}

const configuredBaseUrl = (import.meta.env as ImportMetaEnv).VITE_API_BASE_URL;

function getPublicBaseUrl(value: unknown): string {
  if (typeof value !== "string" || !value.trim()) return "";
  if (value.trim() === "/") return "/";

  try {
    const url = new URL(value.trim());
    if (
      (url.protocol !== "https:" &&
        !(
          url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)
        )) ||
      url.username ||
      url.password ||
      url.search ||
      url.hash
    ) {
      return "";
    }
    return url.href.replace(/\/+$/, "");
  } catch {
    return "";
  }
}

export const apiConfiguration = {
  baseUrl: getPublicBaseUrl(configuredBaseUrl),
  connected: Boolean(configuredBaseUrl?.trim()),
};
