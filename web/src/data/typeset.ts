// Straight quotation marks and apostrophes, as feeds and models write them, set as curly ones.
// Applied once, where the pipeline's files enter the site (load.ts), and only to fields that are
// read as prose. Everything else (addresses, identifiers, chart drawings) is left exactly as it
// came: a curled quote inside an SVG attribute or a URL breaks it.

/** "It's" → "It’s", "a 'b'" → "a ‘b’", "\"c\"" → "“c”", "the '90s" → "the ’90s". */
export function curlyQuotes(text: string): string {
  return text
    .replace(/(?<=\w)'(?=\w)/g, "’")
    .replace(/(^|[\s(\[—–-])'(?=\d\d(?:s|\b))/g, "$1’")
    .replace(/(^|[\s(\[—–-])'/g, "$1‘")
    .replace(/'/g, "’")
    .replace(/(^|[\s(\[—–-])"/g, "$1“")
    .replace(/"/g, "”");
}

/** Keys whose values readers see as prose. A key missing here only loses curly quotes. */
const PROSE = new Set([
  "body_markdown",
  "body_note",
  "caption",
  "claim",
  "claim_headline",
  "condition",
  "delta_line",
  "extract",
  "finding",
  "headline",
  "label",
  "labels",
  "left_points",
  "lens_summary",
  "mechanism",
  "node_headline",
  "open_note",
  "opening_line",
  "prior_view",
  "question",
  "quote",
  "reason",
  "reason_sentence",
  "revised_view",
  "right_points",
  "source_name",
  "status_reason",
  "story_so_far",
  "subtitle",
  "text",
  "title",
  "unknown_note",
  "verb_label",
  "verbatim_excerpt",
  "watching",
  "what_changes_the_story",
  "why_it_matters",
]);

/** A copy of `value` with `curlyQuotes` applied to every string held under a PROSE key. */
export function typesetStrings<T>(value: T, key = ""): T {
  if (typeof value === "string") return (PROSE.has(key) ? curlyQuotes(value) : value) as T;
  if (Array.isArray(value)) return value.map((v) => typesetStrings(v, key)) as T;
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, typesetStrings(v, k)])) as T;
  }
  return value;
}
