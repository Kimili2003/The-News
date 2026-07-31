/**
 * Treat URLs returned by external providers as untrusted display data.
 *
 * React prevents some dangerous schemes, but validating here keeps every
 * outbound link consistent and avoids rendering credentials embedded in a
 * provider URL.
 */
export function safeExternalUrl(value: unknown): string | null {
  if (typeof value !== "string" || !value.trim()) return null;

  try {
    const url = new URL(value);
    if (!["http:", "https:"].includes(url.protocol)) return null;
    if (url.username || url.password) return null;
    return url.toString();
  } catch {
    return null;
  }
}
