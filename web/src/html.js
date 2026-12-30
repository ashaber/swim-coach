// Shared HTML escaping and link safety for the string-template renderers.

export function esc(value) {
  if (value === null || value === undefined) return '';
  return String(value).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
}

/** A URL safe to put in an `href`, or null if it isn't one.
 *
 * `esc()` is NOT sufficient on its own here. Escaping defuses quote/angle-
 * bracket injection *into the attribute*, but `href="javascript:alert(1)"`
 * needs no escaping to be dangerous -- the browser executes it on tap
 * regardless. `WorkoutStep.reference_url` is a plain `str` with no
 * validation (models.py keeps optional fields loose on purpose) and is
 * reachable from a coach-authored `session_overrides.structured` payload,
 * so the scheme has to be rejected outright rather than merely escaped.
 *
 * Allow-list, not deny-list: only `http:`/`https:` pass. Parsed with `URL`
 * rather than a string prefix check, so casing, leading/trailing
 * whitespace, and percent-encoding tricks all normalize before the
 * comparison instead of slipping past a naive `startsWith`. A rejected or
 * unparseable URL returns null and the caller falls back to plain text --
 * the athlete still sees the text, just without a link.
 *
 * Used for structured-workout links (views.js) and markdown links (markdown.js). */
export function safeHref(url) {
  if (!url) return null;
  try {
    const parsed = new URL(String(url).trim());
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? parsed.href : null;
  } catch {
    return null; // relative or malformed -- nothing safe to link to
  }
}
