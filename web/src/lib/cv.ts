import { countOf } from "@/lib/agent";
import type { CvChange, CvForJob, CvStanding } from "@/lib/api/client";
import { paperName } from "@/lib/paper";

const ORDERS: CvChange["kind"][] = ["skills", "points", "projects"];

function isOrder({ kind }: Pick<CvChange, "kind">): boolean {
  return ORDERS.includes(kind);
}

/** What the two buttons under a suggestion say. */
export function suggestionWords(change: Pick<CvChange, "kind" | "doubts">): { use: string; keep: string } {
  if (change.kind === "left_out") return { use: "Leave it out", keep: "Keep it" };
  if (isOrder(change)) return { use: "Use this order", keep: "Keep mine" };
  return change.doubts.length ? { use: "Yes, use it", keep: "No, keep mine" } : { use: "Use it", keep: "Keep mine" };
}

/** What someone decided, and what the way back is called and leads to. */
export function settledWords(change: Pick<CvChange, "kind" | "state" | "after" | "by_hand">): {
  said: string;
  back: string;
  state: CvChange["state"];
} {
  const leavesOut = change.kind === "left_out";
  if (change.state !== "accepted") {
    const said = leavesOut ? "You kept it" : isOrder(change) ? "You kept your order" : "You kept yours";
    return { said, back: "See the suggestion", state: "open" };
  }
  // Something that's back needs no suggestion to take it out again.
  if (leavesOut || !change.after.length) return { said: "Left out of this CV", back: "Put it back", state: "skipped" };
  if (change.by_hand) return { said: "In your own words", back: "Undo", state: "skipped" };
  return { said: isOrder(change) ? "Sorted for this job" : "Changed for this job", back: "Undo", state: "open" };
}

const PLACES = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"];

/** What an order puts on top, and where that was: "the third". */
export function movedUp({ before, after }: Pick<CvChange, "before" | "after">): { first: string; from: string } {
  const first = after[0] ?? "";
  const place = before.indexOf(first);
  return { first, from: PLACES[place] ? `the ${PLACES[place]}` : "further down" };
}

/** Every change by its ID. */
export function changesById({ changes }: Pick<CvForJob, "changes">): Map<string, CvChange> {
  return new Map(changes.map((change) => [change.id, change]));
}

/** A key for each of these, also when two are the same. */
export function keysOf(names: string[]): string[] {
  const times = new Map<string, number>();
  return names.map((name) => {
    const before = times.get(name) ?? 0;
    times.set(name, before + 1);
    return before ? `${name}-${before}` : name;
  });
}

export function paragraphsOf(text: string): string[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

/** "about 1.5 pages" */
export function pagesLabel(pages: number): string {
  return `about ${pages === 1 ? "1 page" : `${pages} pages`}`;
}

/** Suggestions that can be accepted without a question. The others ask for what only the person
 * can tell. */
export function sureOnes({ changes }: Pick<CvForJob, "changes">): number {
  return changes.filter(({ state, doubts }) => state === "open" && !doubts.length).length;
}

/** Whether someone has looked for changes yet. Before that there are only their own. */
export function wasLookedAt({ steps }: Pick<CvForJob, "steps">): boolean {
  return steps.length > 0;
}

/** How far a CV is, in a list. */
export function cvStandingLabel({ state }: CvStanding): string {
  return { writing: "Being read next to the ad", open: "Suggestions to look at", ready: "Ready" }[state];
}

export function suggestionsLabel(open: number): string {
  return `${countOf(open, "suggestion")} to look at`;
}

export function changesLabel(accepted: number): string {
  return `${countOf(accepted, "change")} for this job`;
}

/** What someone's CV is called as a file: "Mira Lind, CV, Tulva". */
export function cvName(person: string | null, company: string | null = null): string {
  return paperName(person, "CV", company);
}
