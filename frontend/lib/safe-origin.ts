/**
 * Return only a normalized HTTP(S) origin for security-policy construction.
 * Paths, query strings, and fragments are deliberately discarded so raw
 * environment text can never be interpolated into a CSP header.
 */
export function safeHttpOrigin(value: string | undefined): string | null {
  if (!value?.trim()) return null;

  try {
    const url = new URL(value);
    if (!["http:", "https:"].includes(url.protocol)) return null;
    if (url.username || url.password) return null;
    return url.origin;
  } catch {
    return null;
  }
}
