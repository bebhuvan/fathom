// Where a story's quotes go on its page: the first is the pull quote, set after the paragraph that
// first cites it; each other sits beside the first paragraph citing it, and any no paragraph cites
// are listed together after the text.
import { citedIn } from "../components/vocabulary.ts";

export interface Placed<Q> {
  pull: Q | undefined;
  /** The paragraph the pull quote follows; -1 when there are no paragraphs, so it follows the head. */
  pullAfter: number;
  /** For each paragraph, the quotes set beside it. */
  beside: Q[][];
  /** Quotes no paragraph cites. */
  loose: Q[];
}

export function placeQuotes<Q extends { idx: number }>(paras: string[], receipts: Q[]): Placed<Q> {
  const [pull, ...rest] = receipts;
  const firstCiting = (idx: number) => paras.findIndex((p) => citedIn(p).includes(idx));
  return {
    pull,
    pullAfter: paras.length === 0 ? -1 : Math.max(0, firstCiting(pull?.idx ?? -1)),
    beside: paras.map((_, i) => rest.filter((r) => firstCiting(r.idx) === i)),
    loose: rest.filter((r) => firstCiting(r.idx) === -1),
  };
}

/**
 * True when a piece's first line is a thank-you note rather than the writer's opening (essays often
 * begin "Many thanks to … for reading drafts"). Such a line is no way into the piece, so the home
 * page does not lead with it; the read still appears, by its title.
 */
export function isAcknowledgement(line: string): boolean {
  return /^\W*(many thanks|thanks (?:to|for)|thank you|special thanks|i(?:'|’)m (?:grateful|indebted)|i am (?:grateful|indebted)|with thanks)\b/i.test(
    line.trim(),
  );
}
