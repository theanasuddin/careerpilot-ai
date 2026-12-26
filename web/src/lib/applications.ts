import type { Application, ApplicationEvent, FullProfile } from "@/lib/api/client";

export type Stage = Application["stage"];
export type Outcome = NonNullable<Application["outcome"]>;

/** The stages of an application that's still going on, in order. */
export const STAGES = ["saved", "applied", "interview", "offer"] as const satisfies Stage[];
export type OpenStage = (typeof STAGES)[number];
export const OUTCOMES = ["rejected", "no_answer", "withdrawn", "accepted"] as const satisfies Outcome[];

export const STAGE_LABELS: Record<Stage, string> = {
  saved: "Saved",
  applied: "Applied",
  interview: "Interview",
  offer: "Offer",
  closed: "Closed",
};

export const OUTCOME_LABELS: Record<Outcome, string> = {
  rejected: "Rejected",
  no_answer: "No answer",
  withdrawn: "You withdrew",
  accepted: "You took the job",
};

/** Where a job is, in a word or two. A closed one says how it ended. */
export function whereLabel({ stage, outcome }: Pick<Application, "stage" | "outcome">): string {
  return stage === "closed" && outcome ? OUTCOME_LABELS[outcome] : STAGE_LABELS[stage];
}

/** Green is for good news only. */
export function isGoodNews({ stage, outcome }: Pick<Application, "stage" | "outcome">): boolean {
  return stage === "closed" ? outcome === "accepted" : stage !== "saved";
}

// Days

const DAY = 24 * 60 * 60 * 1000;

/** The start of "2027-01-14" on the person's own clock. `new Date("2027-01-14")` is UTC. */
export function dayOf(iso: string): Date {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year!, month! - 1, day);
}

/** "2027-01-14" for a moment on the person's own clock. */
export function isoDay(date: Date): string {
  const two = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
}

/** 1 for tomorrow and -1 for yesterday. */
export function daysUntil(iso: string, now: Date = new Date()): number {
  return Math.round((dayOf(iso).getTime() - dayOf(isoDay(now)).getTime()) / DAY);
}

/** "Today", "Tomorrow", "Yesterday" or "Thu 14 Jan", with the year when it's another one. */
export function dayLabel(iso: string, now: Date = new Date()): string {
  return nearDay(iso, now) ?? dateLabel(iso, now, { weekday: "short" });
}

/** The same without the weekday, for days that are over: "Yesterday" or "14 Jan". */
export function pastLabel(iso: string, now: Date = new Date()): string {
  return nearDay(iso, now) ?? dateLabel(iso, now);
}

/** For the middle of a sentence: "yesterday" or "on 14 Jan". */
export function pastPhrase(iso: string, now: Date = new Date()): string {
  return nearDay(iso, now)?.toLowerCase() ?? `on ${dateLabel(iso, now)}`;
}

/** The same for a day that's coming: "tomorrow", "on Monday", or "on 14 Jan" when it's further off. */
export function soonPhrase(iso: string, now: Date = new Date()): string {
  const near = nearDay(iso, now)?.toLowerCase();
  if (near) return near;
  const days = daysUntil(iso, now);
  const thisWeek = days > 0 && days < 7;
  return `on ${thisWeek ? dayOf(iso).toLocaleDateString("en-GB", { weekday: "long" }) : dateLabel(iso, now)}`;
}

function nearDay(iso: string, now: Date): string | undefined {
  return { "-1": "Yesterday", "0": "Today", "1": "Tomorrow" }[String(daysUntil(iso, now))];
}

/** "14 Jan", with the year when it's another one. */
export function dateLabel(iso: string, now: Date = new Date(), more: Intl.DateTimeFormatOptions = {}): string {
  const date = dayOf(iso);
  const year = date.getFullYear() === now.getFullYear() ? undefined : "numeric";
  // Some versions of ICU put a comma after the weekday.
  return date.toLocaleDateString("en-GB", { ...more, day: "numeric", month: "short", year }).replace(",", "");
}

/** "Applied today", "Applied 12 days ago", or the date once it's over a month ago. */
export function appliedLabel(iso: string, now: Date = new Date()): string {
  const days = -daysUntil(iso, now);
  return days > 1 && days < 31 ? `Applied ${days} days ago` : `Applied ${pastPhrase(iso, now)}`;
}

/** "Today, 14:05", "22 Dec, 14:05" or "3 Nov 2025, 09:30". */
export function momentLabel(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const time = date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  if (daysUntil(isoDay(date), now) === 0) return `Today, ${time}`;
  const year = date.getFullYear() === now.getFullYear() ? undefined : "numeric";
  return `${date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year })}, ${time}`;
}

/** For the middle of a sentence: "today at 14:05" or "on 22 Dec at 14:05". */
export function momentPhrase(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const time = date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return `${pastPhrase(isoDay(date), now)} at ${time}`;
}

/** When most offices in Europe are closed. Easter moves, so it isn't here. */
const CLOSED = ["12-24", "12-25", "12-26", "01-01", "01-06", "05-01"];

/** Ten days on, or the next day after that when someone is there to answer. */
export function followUpDay(now: Date, days = 10): string {
  const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() + days);
  while ([0, 6].includes(day.getDay()) || CLOSED.includes(isoDay(day).slice(5))) day.setDate(day.getDate() + 1);
  return isoDay(day);
}

/** What to send an employer who hasn't answered, for the person to change as they like. */
export function followUpMessage(
  { job, applied_on }: Pick<Application, "job" | "applied_on">,
  person: Pick<FullProfile, "full_name" | "phone"> | undefined,
): { subject: string; body: string } {
  const on = applied_on
    ? ` on ${dayOf(applied_on).toLocaleDateString("en-GB", { day: "numeric", month: "long" })}`
    : "";
  const body = [
    "Hello,",
    `I applied for the ${job.title} job at ${job.company.name}${on} and would like to ask how the hiring is going. I'm still interested, and happy to send anything else that would help.`,
    ["Kind regards,", person?.full_name, person?.phone].filter(Boolean).join("\n"),
  ];
  return { subject: `My application for ${job.title}`, body: body.join("\n\n") };
}

// The board

/** What a card on the board says about the CV, the letter and the answers, until the application is
 * sent: "CV ready, letter drafted, 2 answers". */
export function papersLabel({
  stage,
  letter,
  cv,
  answers,
}: Pick<Application, "stage" | "letter" | "cv" | "answers">): string | null {
  if (stage !== "saved") return null;
  const both = cv?.state === "ready" && letter?.state === "approved";
  const parts = [
    ...(both
      ? ["CV and letter ready"]
      : [
          cv && { writing: "CV being read", open: "CV started", ready: "CV ready" }[cv.state],
          letter && { writing: "letter being written", draft: "letter drafted", approved: "letter ready" }[letter.state],
        ]),
    answers > 0 && (answers === 1 ? "1 answer" : `${answers} answers`),
  ].filter(Boolean);
  const said = parts.join(", ");
  return said ? said.charAt(0).toUpperCase() + said.slice(1) : null;
}

/** The last day to apply for a job that someone has saved, unless it's too late already. */
export function lastDay({ stage, job }: Application, now: Date = new Date()): string | null {
  const open = stage === "saved" && !job.closed_at && job.closes_on;
  return open && daysUntil(open, now) >= 0 ? open : null;
}

/** What has a date comes first, the soonest on top. After that, whatever moved last. */
export function inOrder(applications: Application[], now: Date = new Date()): Application[] {
  const due = (each: Application) =>
    [each.next?.on, each.interview?.on, lastDay(each, now)].filter((on) => on != null).toSorted()[0] ?? "9999";
  return applications.toSorted((a, b) => due(a).localeCompare(due(b)) || b.moved_at.localeCompare(a.moved_at));
}

export type Due = { application: Application; kind: "step" | "interview" | "closing"; on: string; text: string };

/** Interviews and whatever else someone has to do in the coming days, and what they should have
 * done by now. */
export function comingUp(applications: Application[], days: number, now: Date = new Date()): Due[] {
  const due = applications.flatMap((application): Due[] => {
    const { next, interview } = application;
    const closes = lastDay(application, now);
    const talk = interview && [interview.name, interview.at].filter(Boolean).join(", ");
    return [
      ...(interview ? [{ application, kind: "interview" as const, on: interview.on, text: talk! }] : []),
      ...(next?.on ? [{ application, kind: "step" as const, on: next.on, text: next.text }] : []),
      ...(closes ? [{ application, kind: "closing" as const, on: closes, text: "Last day to apply" }] : []),
    ];
  });
  return due.filter(({ on }) => daysUntil(on, now) <= days).toSorted((a, b) => a.on.localeCompare(b.on));
}

// The history

const ORDER: Stage[] = [...STAGES, "closed"];
const EVENT_TITLES: Record<Exclude<ApplicationEvent["kind"], "stage">, string> = {
  note: "Note",
  letter: "Cover letter approved",
  answer: "Answer ready",
  cv: "CV ready",
};

/** What happened, in the words of the person's own history. `before` is the move before it. */
export function eventTitle(event: ApplicationEvent, before?: ApplicationEvent): string {
  if (event.kind === "note" && event.by_agent) return "Note from the agent";
  if (event.kind !== "stage") return EVENT_TITLES[event.kind];
  const stage = event.stage ?? "saved";
  if (event.outcome) return event.outcome === "no_answer" ? "Closed without an answer" : OUTCOME_LABELS[event.outcome];
  const label = STAGE_LABELS[stage];
  if (before?.stage === "closed") return `Opened again: ${label.toLowerCase()}`;
  if (before?.stage && ORDER.indexOf(stage) < ORDER.indexOf(before.stage)) return `Moved back to ${label.toLowerCase()}`;
  // The person did the rest, and the agent only wrote it down for them.
  return event.by_agent && stage === "saved" ? "Saved by the agent" : label;
}

/** The stage an application was at before it was closed. The history starts with the newest. */
export function stageBeforeClosing(events: ApplicationEvent[]): OpenStage {
  const before = events.find(({ kind, stage }) => kind === "stage" && stage !== "closed");
  return STAGES.find((stage) => stage === before?.stage) ?? "saved";
}
