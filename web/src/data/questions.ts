// The questions we follow, sorted by what has happened to them: those a source has moved (they
// have at least one entry), newest entry first, and those still waiting for their first. Pure.
import type { Question } from "./collection.ts";

export interface QuestionsByActivity {
  moved: Question[];
  waiting: Question[];
}

const latest = (q: Question) => q.thread.nodes.at(-1)?.event_date ?? "";

export function byActivity(questions: Question[]): QuestionsByActivity {
  const moved = questions
    .filter((q) => q.thread.nodes.length > 0)
    .sort((a, b) => latest(b).localeCompare(latest(a)) || b.thread.nodes.length - a.thread.nodes.length);
  const waiting = questions
    .filter((q) => q.thread.nodes.length === 0)
    .sort((a, b) => b.thread.started_at.localeCompare(a.thread.started_at));
  return { moved, waiting };
}
