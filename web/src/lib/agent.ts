import { withShortLinks } from "@/lib/adding";
import type { Chat, ChatRef, Run, RunStep } from "@/lib/api/client";
import { dateLabel, isoDay } from "@/lib/applications";

export type RunStatus = Run["status"];

export const STATUS_WORDS: Record<RunStatus, string> = {
  working: "Working on it",
  waiting: "Waiting for you",
  done: "Done",
  stopped: "Stopped",
  failed: "Broke off",
};

/** Nothing more will come of it. */
export function isOver(status: RunStatus): boolean {
  return status !== "working" && status !== "waiting";
}

/** What a chat or a run is called. Nobody asked for the scout's, so it can't be a question. */
export function titleOf({ scheduled, goal, created_at }: Pick<Run, "scheduled" | "goal" | "created_at">): string {
  return scheduled ? `Daily picks, ${dateLabel(isoDay(new Date(created_at)))}` : withShortLinks(goal);
}

/** A chat with the latest state of one of its runs, or with a run that has just begun. */
export function withRun(chat: Chat, run: Run): Chat {
  const known = chat.runs.some(({ id }) => id === run.id);
  return { ...chat, runs: known ? chat.runs.map((old) => (old.id === run.id ? run : old)) : [...chat.runs, run] };
}

/** A chat the way the list of earlier ones shows it. */
export function refOf({ id, runs }: Chat, now: Date = new Date()): ChatRef {
  const [first, last] = [runs[0]!, runs.at(-1)!];
  return {
    id,
    scheduled: first.scheduled,
    goal: first.goal,
    status: last.status,
    questions: runs.length,
    tokens: runs.reduce((sum, run) => sum + run.tokens, 0),
    created_at: first.created_at,
    updated_at: last.finished_at ?? now.toISOString(),
  };
}

/** Whether the agent is thinking about what to do next, with no step under way. */
export function isThinking({ status, steps }: Pick<Run, "status" | "steps">): boolean {
  return status === "working" && steps.every((step) => ["done", "declined", "failed"].includes(step.status));
}

/** The steps that a run has finished since `before`. */
export function justDone(before: Pick<Run, "steps"> | undefined, run: Pick<Run, "steps">): RunStep[] {
  const known = new Set(before?.steps.filter(({ status }) => status === "done").map(({ position }) => position));
  return run.steps.filter(({ position, status }) => status === "done" && !known.has(position));
}

/** Whether a run has put anything on the board, or moved it there. */
export function changedBoard(steps: Pick<RunStep, "kind" | "status" | "jobs">[]): boolean {
  return steps.some(
    ({ kind, status, jobs }) =>
      status === "done" &&
      (kind === "save_jobs" ||
        kind === "update_application" ||
        // A job from a link only goes there when they've asked for that.
        (kind === "add_job" && jobs.some((job) => job.application_id))),
  );
}

/** Where to find what a step wrote for a job. */
const WRITTEN: Partial<Record<RunStep["kind"], { name: string; action: string; hint: string; path: string }>> = {
  draft_cover_letter: {
    name: "Cover letter",
    action: "Read the letter",
    hint: "Read it, change what you like, and approve it",
    path: "#letter",
  },
  suggest_cv_changes: {
    name: "CV",
    action: "Go through the changes",
    hint: "Say yes or no to each change",
    path: "/cv",
  },
  prepare_interview: {
    name: "Interview questions",
    action: "See the questions and practise",
    hint: "See what on your profile answers each, and practise",
    path: "/interview",
  },
};

export type Written = { name: string; action: string; hint: string; job: string; href: string };

/** The letter, the CV or the questions that a step was about, or null when it wrote nothing. */
export function writtenBy({ kind, status, jobs: [job] }: Pick<RunStep, "kind" | "status" | "jobs">): Written | null {
  const found = WRITTEN[kind];
  if (!found || status !== "done" || !job?.application_id) return null;
  const { path, ...words } = found;
  return { ...words, job: `${job.title} at ${job.company}`, href: `/applications/${job.application_id}${path}` };
}

/** Everything a run wrote. A letter that it wrote twice is there once. */
export function writtenIn(steps: Pick<RunStep, "kind" | "status" | "jobs">[]): Written[] {
  const found = steps.map(writtenBy).filter((written) => written !== null);
  return [...new Map(found.map((written) => [written.href, written])).values()];
}

/** What someone might say next, for the box under an answer. */
export function nextHint(steps: Pick<RunStep, "kind" | "status">[]): string {
  const did = (kind: RunStep["kind"]) => steps.some((step) => step.kind === kind && step.status === "done");
  if (did("draft_cover_letter")) return "Write it again, but shorter";
  if (did("suggest_cv_changes")) return "Do the same for the next one";
  if (did("prepare_interview")) return "What should I ask them at the end?";
  if (did("add_job")) return "Write a letter for it";
  if (did("list_applications")) return "Which one should I ask about first?";
  return "Why is the first one better than the second?";
}

/** An answer's paragraphs, and its lists as lists of points. */
export function answerBlocks(text: string): (string | string[])[] {
  const blocks: (string | string[])[] = [];
  for (const line of text.split("\n").map((line) => line.trim()).filter(Boolean)) {
    const point = /^(?:[-*\u2022]|\d+[.)]) +(.+)$/.exec(line)?.[1];
    const last = blocks.at(-1);
    if (!point) blocks.push(line);
    else if (Array.isArray(last)) last.push(point);
    else blocks.push([point]);
  }
  return blocks;
}

/** "0.8 s", "14 s" or "2 min 5 s". */
export function durationLabel(milliseconds: number): string {
  const seconds = Math.max(milliseconds, 100) / 1000;
  if (seconds < 9.95) return `${seconds.toFixed(1)} s`;
  const whole = Math.round(seconds);
  if (whole < 60) return `${whole} s`;
  return whole % 60 ? `${Math.floor(whole / 60)} min ${whole % 60} s` : `${whole / 60} min`;
}

export function countOf(count: number, one: string, many: string = `${one}s`): string {
  return `${count.toLocaleString("en")} ${count === 1 ? one : many}`;
}

/** The time of day, on the person's own clock: "18:42". */
export function timeLabel(date: Date): string {
  return date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
}

/** When someone gets a new day's questions. The API counts days in UTC. */
export function nextDay(now: Date = new Date()): Date {
  return new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1));
}
