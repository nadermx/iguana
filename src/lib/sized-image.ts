/**
 * Smaller copies of our own images, made by nginx (`/img/<width>/media/...`, ansible/files/nginx.conf.j2) and
 * cached there. A show poster is 400 to 500 KB at full size and is drawn in a card a phone's width across, so
 * the full file was most of every page's weight.
 *
 * Any of our own `/media/` images is rewritten, whatever its name: uploads arrive from the admin, the /chat/
 * agent and people's own Claude Code, so nothing may depend on a naming rule. The path is percent-encoded here
 * and nginx forwards it still encoded. A file nginx cannot resize (HEIC, over 30 MB, missing) is answered with
 * the original, so an image always shows. Other hosts are returned untouched.
 */
export const IMAGE_WIDTHS = [320, 480, 640, 960, 1280, 1920] as const;
export type ImageWidth = (typeof IMAGE_WIDTHS)[number];

const OWN_MEDIA = /^(?:https?:\/\/(?:www\.|api\.)?iguanacomedy\.(?:com|mx))?(\/media\/[^?#]+\.(?:jpe?g|png|webp|gif))$/i;

function encodePath(path: string): string {
  // Decode first so an already-encoded name is not encoded twice; a malformed escape is kept as typed.
  let plain = path;
  try {
    plain = decodeURI(path);
  } catch {}
  return plain.split("/").map(encodeURIComponent).join("/");
}

export function sizedImage<T extends string | null | undefined>(url: T, width: ImageWidth): T | string {
  const match = url ? OWN_MEDIA.exec(url.trim()) : null;
  return match ? `/img/${width}${encodePath(match[1]!)}` : url;
}

/** A `srcset` of the given widths, or undefined when the image is not one nginx can resize. */
export function sizedSrcset(url: string | null | undefined, widths: readonly ImageWidth[]): string | undefined {
  if (!url || !OWN_MEDIA.test(url.trim())) return undefined;
  return widths.map((width) => `${sizedImage(url, width)} ${width}w`).join(", ");
}
