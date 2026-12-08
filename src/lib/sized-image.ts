/**
 * Smaller copies of our own images, made by nginx (`/img/<width>/media/...`, ansible/files/nginx.conf.j2) and
 * cached there. A show poster is 400 to 500 KB at full size and is drawn in a card a phone's width across, so
 * the full file was most of every page's weight.
 *
 * Only our own `/media/` files with a plain name are rewritten; anything else (another host, a name nginx would
 * have to decode) is returned untouched. nginx answers a file it cannot resize with the original, so a bad
 * image still shows.
 */
export const IMAGE_WIDTHS = [320, 480, 640, 960, 1280, 1920] as const;
export type ImageWidth = (typeof IMAGE_WIDTHS)[number];

const OWN_MEDIA = /^(?:https?:\/\/(?:www\.)?iguanacomedy\.com)?(\/media\/[A-Za-z0-9._\-/]+\.(?:jpe?g|png|webp|gif))$/i;

export function sizedImage<T extends string | null | undefined>(url: T, width: ImageWidth): T | string {
  const match = url ? OWN_MEDIA.exec(url.trim()) : null;
  return match ? `/img/${width}${match[1]}` : url;
}

/** A `srcset` of the given widths, or undefined when the image is not one nginx can resize. */
export function sizedSrcset(url: string | null | undefined, widths: readonly ImageWidth[]): string | undefined {
  if (!url || !OWN_MEDIA.test(url.trim())) return undefined;
  return widths.map((width) => `${sizedImage(url, width)} ${width}w`).join(", ");
}
