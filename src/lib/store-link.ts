import type { Locale } from "../i18n/locale";
import { site } from "../content/site";

/** Merch is its own site, backend/store (docs/store.md). It takes its language from `?lang=`. */
export function storeHref(locale: Locale): string {
  return `${site.storeUrl}/?lang=${locale}`;
}
