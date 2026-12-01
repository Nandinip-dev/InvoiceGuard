export const APP_NAME = "InvoiceGuard";
export const APP_TITLE = "InvoiceGuard – AI Invoice Automation";
export const APP_DESCRIPTION = "Intelligent invoice monitoring and payment reminder automation.";

export function pageHead(title: string | undefined, description: string) {
  const fullTitle = title ? `${title} | ${APP_NAME}` : APP_TITLE;
  return {
    meta: [
      { title: fullTitle },
      { name: "description", content: description },
      { property: "og:title", content: fullTitle },
      { property: "og:description", content: description },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  };
}
