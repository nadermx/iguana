/**
 * Short notices shown on every page until a set moment, then gone by themselves (owner, 2026-12-13: Brian Lara
 * postponed on the night, "auto disappear after 10pm so anyone who shows up and checks the site sees").
 * Pages render per request, so a notice past its `until` simply stops rendering; no deploy needed to remove it.
 * Times are ISO with the Cancun offset (-05:00). Keep the text free of em dashes.
 */
export type SiteNotice = { until: string; en: string; es: string };

export const SITE_NOTICES: SiteNotice[] = [
  {
    until: "2026-12-14T00:00:00-05:00",
    en: "Tonight's show, Brian Lara (Sunday 13 December), is postponed. We have emailed everyone with tickets, and their tickets stay valid.",
    es: "El show de esta noche, Brian Lara (domingo 13 de diciembre), se pospone. Ya escribimos a quienes compraron boletos, y sus boletos siguen válidos.",
  },
];

export function activeNotices(now: Date = new Date()): SiteNotice[] {
  return SITE_NOTICES.filter((n) => now.getTime() < new Date(n.until).getTime());
}
