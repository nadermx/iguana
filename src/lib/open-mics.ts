import type { KintanaPublicEvent } from "@kintana/sdk";

import type { Locale } from "../i18n/locale";
import { t } from "../i18n/ui";
import { formatEventTime, sortEventsAscending } from "./events";

/** Set on the weekly open mic nights by `manage.py setup_open_mics`. */
export const OPEN_MIC_TAG = "open-mic";

export function isOpenMic(evt: KintanaPublicEvent): boolean {
  return (evt.tags ?? []).includes(OPEN_MIC_TAG);
}

/**
 * The next night that can still be reserved in each language. A sold-out Tuesday is skipped in favour of the
 * following one, so a Reserve button never lands on a night with no seats left.
 */
export function nextBookableOpenMics(events: KintanaPublicEvent[]): { es?: KintanaPublicEvent; en?: KintanaPublicEvent } {
  const { es, en } = bookableOpenMics(events);
  return { es: es[0], en: en[0] };
}

/**
 * Every bookable night in each language, soonest first.
 *
 * The page leads with the next one, but it has to offer the ones after it too. Somebody who cannot make this
 * Tuesday has nothing to book otherwise, and there are thirty-one nights on sale at a time: only ever selling
 * the nearest one leaves the rest of them empty by construction.
 */
export function bookableOpenMics(events: KintanaPublicEvent[]): { es: KintanaPublicEvent[]; en: KintanaPublicEvent[] } {
  const bookable = sortEventsAscending(events.filter((evt) => isOpenMic(evt) && evt.status === "on-sale"));
  return {
    es: bookable.filter((evt) => evt.language === "es"),
    en: bookable.filter((evt) => evt.language === "en"),
  };
}

/** 5000 MXN -> "50 MXN". The shared formatMinorUnitsPrice prints the currency twice ("MX$50MXN"). */
/**
 * True when reserving costs nothing, which is the whole offer the ads are built on.
 *
 * A null price is NOT free. It means the show has no ticket types yet, so nobody knows what it costs, and
 * treating the two the same advertised a paid show as "Gratis" on the events index.
 */
export function isFreeToReserve(evt: KintanaPublicEvent): boolean {
  return evt.priceFrom === 0;
}

export function formatSeatPrice(evt: KintanaPublicEvent, locale: Locale): string {
  // Never "0 MXN": a price of nothing is a word, not a number.
  if (evt.priceFrom == null || evt.priceFrom === 0) return "";
  const amount = new Intl.NumberFormat(locale === "es" ? "es-MX" : "en-US", { maximumFractionDigits: 2 }).format(
    evt.priceFrom / 100,
  );
  return `${amount} ${(evt.priceCurrency ?? "").toUpperCase()}`.trim();
}

/**
 * A night whose reservations are gone is NOT a night nobody can come to, so a sold-out open mic says so and says
 * how. All 80 seats are reservable since 2026-09-30, so no seats are kept back: the way in is the no-shows (a
 * night with 60 reservations saw 20 to 30 arrive), and the copy says that rather than promise a number.
 */

export function walkInLine(evt: KintanaPublicEvent, locale: Locale): string {
  const doors = formatEventTime(evt.doorsOpen, locale);
  // es-MX writes "8:00 p.m.", which would end the sentence on a doubled full stop.
  const line = doors ? t(locale, "openMic.walkIn", { doors }) : t(locale, "openMic.walkInNoTime");
  return line.replace(/\.\.$/, ".");
}

/**
 * Why to turn up at doors (owner, 2026-11-30): reservations run past the room because not everyone comes, so a
 * reservation is a place in the queue and the seats go to whoever checks in first. Said beside the checkout, and
 * in the same words on the order page and in the emails (backend `sales.sharing.show_up_line`).
 */
export function showUpLine(evt: KintanaPublicEvent, locale: Locale): string {
  const doors = formatEventTime(evt.doorsOpen, locale);
  return doors ? t(locale, "openMic.showUp", { doors }) : t(locale, "openMic.showUpNoTime");
}

/**
 * Every open mic night still to come in each language, sold-out ones included, soonest first. The lander shows a
 * sold-out night as sold out (with how to get in anyway) rather than hiding it, since it is still happening.
 */
export function upcomingOpenMics(events: KintanaPublicEvent[]): { es: KintanaPublicEvent[]; en: KintanaPublicEvent[] } {
  const nights = sortEventsAscending(
    events.filter((evt) => isOpenMic(evt) && (evt.status === "on-sale" || evt.status === "sold-out")),
  );
  return {
    es: nights.filter((evt) => evt.language === "es"),
    en: nights.filter((evt) => evt.language === "en"),
  };
}

/** The same fact, short enough to sit under the sold-out strip on a poster. The asterisk answers the strip's. */
export function walkInNote(evt: KintanaPublicEvent, locale: Locale): string {
  const doors = formatEventTime(evt.doorsOpen, locale);
  return doors ? t(locale, "openMic.walkInNote", { doors }) : t(locale, "openMic.walkInNoteNoTime");
}
