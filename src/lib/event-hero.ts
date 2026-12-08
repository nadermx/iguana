import type { KintanaPublicEvent } from "@kintana/sdk";

import { site } from "../content/site";
import type { Locale } from "../i18n/locale";
import { formatEventScheduleLine } from "./events";

/** The club itself, as opposed to a guest venue we do not own a Google listing for. */
const HOME_VENUE_SLUG = "iguana-comedy";

export function eventHeroImageUrl(
  event: Pick<KintanaPublicEvent, "imageUrl" | "imageUrlMobile">
): string | null {
  return event.imageUrl?.trim() || event.imageUrlMobile?.trim() || null;
}

export function absoluteMediaUrl(url: string, siteOrigin: string): string {
  if (/^https?:\/\//i.test(url)) return url;
  const path = url.startsWith("/") ? url : `/${url}`;
  return `${siteOrigin.replace(/\/$/, "")}${path}`;
}

export function eventSocialDescription(
  event: KintanaPublicEvent,
  locale: Locale,
  fallback: string
): string {
  const raw =
    event.description?.trim() ||
    event.longDescription?.trim().split(/\r?\n\s*\r?\n/)[0]?.trim() ||
    "";

  if (raw) {
    const singleLine = raw.replace(/\s+/g, " ").trim();
    if (singleLine.length <= 300) return singleLine;
    const cut = singleLine.slice(0, 297);
    const lastSpace = cut.lastIndexOf(" ");
    return `${lastSpace > 200 ? cut.slice(0, lastSpace) : cut}…`;
  }

  const schedule = formatEventScheduleLine(event, locale);
  const venue = eventVenueLabel(event);
  const parts = [schedule, venue].filter(Boolean);
  return parts.length ? parts.join(" · ") : fallback;
}

export function formatEventHeroDateParts(dateInput: string, locale: Locale = "en") {
  const raw = dateInput.trim();
  const fmtLocale = locale === "es" ? "es-MX" : "en-GB";
  let d: Date;
  const isoDay = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raw);
  if (isoDay) {
    d = new Date(Number(isoDay[1]), Number(isoDay[2]) - 1, Number(isoDay[3]));
  } else {
    const t = Date.parse(raw);
    if (!Number.isFinite(t)) return null;
    d = new Date(t);
  }
  return {
    weekday: new Intl.DateTimeFormat(fmtLocale, { weekday: "short" }).format(d),
    day: String(d.getDate()),
    month: new Intl.DateTimeFormat(fmtLocale, { month: "short" }).format(d),
  };
}

/** Split "Performer - Show title" style names like Kintana event pages. */
export function splitEventDisplayTitle(name: string): { headline: string; subtitle: string | null } {
  // Kintana-era names may separate with a hyphen, en dash or em dash; escapes keep
  // those characters out of our own source while matching the same input.
  const parts = name.split(/\s+[\u2013\u2014-]\s+/);
  if (parts.length >= 2) {
    return {
      headline: parts[0]!.trim(),
      subtitle: parts.slice(1).join(", ").trim() || null,
    };
  }
  return { headline: name.trim(), subtitle: null };
}

export function eventVenueMapsUrl(
  event: Pick<KintanaPublicEvent, "venue" | "city">
): string | null {
  const venue = event.venue;
  // Our room opens the Iguana Comedy listing (name, reviews, directions). Bare coordinates open an unnamed dropped
  // pin, which reads as "Maps did not find the club" (owner, 2026-12-08).
  if (venue?.slug === HOME_VENUE_SLUG) return site.venueMapsUrl;
  // Elsewhere search by name and address so Maps lands on the place, and use coordinates only without a name.
  const named = [venue?.name, venue?.address, event.city].filter((part) => part?.trim()).join(", ");
  if (venue?.name?.trim()) return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(named)}`;
  if (venue?.lat != null && venue?.lng != null) {
    return `https://www.google.com/maps/search/?api=1&query=${venue.lat},${venue.lng}`;
  }
  const query = named;
  return query ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}` : null;
}

/** Google Maps iframe embed with no API key; prefers coordinates when available. */
export function eventVenueMapEmbedUrl(
  event: Pick<KintanaPublicEvent, "venue" | "city">
): string | null {
  const venue = event.venue;
  // Our own room at OUR coordinates, not by its Google listing (cid=site.venueMapsCid): the listing's pin is
  // across the street from the door (owner, 2026-12-07). The listing card is lost until the Business Profile
  // pin is moved; a pin on the wrong side of the street was worse.
  if (venue?.slug === HOME_VENUE_SLUG) {
    const { latitude, longitude } = site.venuePostal;
    return `https://maps.google.com/maps?q=${latitude},${longitude}&z=17&output=embed`;
  }
  if (venue?.lat != null && venue?.lng != null) {
    return `https://maps.google.com/maps?q=${venue.lat},${venue.lng}&z=15&output=embed`;
  }
  const query = venue?.address?.trim()
    ? `${venue.name?.trim() ? `${venue.name.trim()}, ` : ""}${venue.address.trim()}`
    : [venue?.name, event.city].filter(Boolean).join(", ");
  return query
    ? `https://maps.google.com/maps?q=${encodeURIComponent(query)}&t=&z=15&ie=UTF8&iwloc=&output=embed`
    : null;
}

export function eventVenueLabel(event: Pick<KintanaPublicEvent, "venue" | "city" | "country">): string {
  if (event.venue?.name?.trim()) return event.venue.name.trim();
  return [event.city, event.country].filter(Boolean).join(", ");
}
