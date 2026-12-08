// A source's name as the pipeline gives it can carry a bracketed part: sometimes the writer
// ("Schneier on Security (Bruce Schneier)"), more often a desk or a beat ("Carbon Brief (Global
// Energy, Grid & Climate Data)"). The site shows the publication's own name, and the writer beside
// it only when the bracket is plainly a person's name. Pure: text in, text out.

/** Words that make a bracketed part an institution, a desk or a beat, not a person. */
const NOT_A_PERSON =
  /\b(Foundation|Institute|Institution|Desk|Data|Medicine|Research|Review|Reviews|Society|University|Press|Magazine|News|World|English|Asia|Europe|Science|Policy|Economics|Energy|Climate|Tech|Geopolitics|Biotech|Pharma|Law|Global|Grid|Curated|Governance|Statecraft|Institutions|Evaluation|Threat|OA|Gold|Annual|Centre|Center|Council|Bank|Fund|Office|Ministry)\b/;
/** Two to four capitalised words, or two such names joined by "&" or "and". */
const NAME = "[A-Z][\\w.'’-]+(?: [A-Z][\\w.'’-]+){1,3}";
const PERSON = new RegExp(`^${NAME}(?: (?:&|and) ${NAME})?$`);

export interface SourceParts {
  /** The publication, without any bracketed part. */
  name: string;
  /** The writer, when the bracket names one; otherwise empty. */
  byline: string;
}

export function sourceParts(raw: string): SourceParts {
  const text = raw.trim();
  const m = /^(.*?)\s*\(([^()]*)\)\s*$/.exec(text);
  if (!m) return { name: text, byline: "" };
  const name = (m[1] ?? "").trim();
  const inner = (m[2] ?? "").trim();
  if (!name) return { name: text, byline: "" };
  return { name, byline: PERSON.test(inner) && !NOT_A_PERSON.test(inner) ? inner : "" };
}
