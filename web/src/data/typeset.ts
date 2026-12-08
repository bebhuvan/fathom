// Straight quotation marks and apostrophes, as feeds and models write them, set as curly ones.
// Applied once, where the pipeline's files enter the site (load.ts), to text that readers see;
// addresses and identifiers are left exactly as they came.

/** "It's" → "It’s", "a 'b'" → "a ‘b’", "\"c\"" → "“c”". */
export function curlyQuotes(text: string): string {
  return text
    .replace(/(?<=\w)'(?=\w)/g, "’")
    .replace(/(^|[\s(\[—–-])'/g, "$1‘")
    .replace(/'/g, "’")
    .replace(/(^|[\s(\[—–-])"/g, "$1“")
    .replace(/"/g, "”");
}

/** Keys whose values are addresses or identifiers, never prose. */
const VERBATIM = /(^|_)(url|uri|slug|id|ids|href|path|code|status|type|kind|class|accession_id)$/i;

/** A copy of `value` with `curlyQuotes` applied to every string except those under VERBATIM keys. */
export function typesetStrings<T>(value: T, key = ""): T {
  if (typeof value === "string") return (VERBATIM.test(key) ? value : curlyQuotes(value)) as T;
  if (Array.isArray(value)) return value.map((v) => typesetStrings(v, key)) as T;
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, typesetStrings(v, k)])) as T;
  }
  return value;
}
