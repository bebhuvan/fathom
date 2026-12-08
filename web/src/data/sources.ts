// A source's name as the pipeline gives it can carry a bracketed part: sometimes the writer
// ("Schneier on Security (Bruce Schneier)"), more often a desk or a beat ("Carbon Brief (Global
// Energy, Grid & Climate Data)"). The site shows the publication's own name, and the writer beside
// it only when the bracket is on this list. A guess from capital letters called "American Economic
// Association" a writer and missed "swyx", so the list is written out. A new writer's bracket is
// dropped until it is added here, which is the safe way to be wrong. Pure: text in, text out.

/** Brackets that name the writer, as they appear in the source registry (quotes set curly). */
const WRITERS = new Set([
  "Ajay Shah & Susan Thomas",
  "Andrew Gelman",
  "Bruce Schneier",
  "Dylan Patel",
  "Govindraj Ethiraj",
  "Hannah Ritchie",
  "Henry Oliver",
  "Hollis Robbins",
  "Iona Italia",
  "Jerusalem Demsas",
  "Joey Politano",
  "Jordan Schneider",
  "Karthik Tadepalli",
  "Lyman Stone",
  "Marc Rubinstein",
  "Narayanan & Kapoor",
  "Nate Silver",
  "Packy McCormick",
  "Phillips O’Brien",
  "Razib Khan",
  "Ruxandra Teslo",
  "Scott Aaronson",
  "Seb Kennedy",
  "Sebastian Raschka",
  "swyx",
  "Terence Tao",
  "Venkatesh Rao",
  "Visakan Veerasamy",
]);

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
  const inner = (m[2] ?? "").trim().replace(/'/g, "’");
  if (!name) return { name: text, byline: "" };
  return { name, byline: WRITERS.has(inner) ? inner : "" };
}
