import { describe, expect, it } from "vitest";

import type { Run, RunStep } from "@/lib/api/client";

import {
  answerBlocks,
  changedBoard,
  countOf,
  durationLabel,
  isOver,
  isThinking,
  justDone,
  nextHint,
  nextDay,
  refOf,
  titleOf,
  withRun,
  writtenBy,
  writtenIn,
} from "./agent";

function step(changes: Partial<RunStep> = {}): RunStep {
  return {
    position: 1,
    kind: "search_jobs",
    title: "Looked for data jobs",
    why: null,
    found: null,
    status: "done",
    jobs: [],
    proposal: null,
    comment: null,
    link: null,
    model: "gpt-oss-120b on Groq",
    tokens: 1200,
    milliseconds: 800,
    ...changes,
  };
}

function run(changes: Partial<Run> = {}): Run {
  return {
    id: "run-1",
    chat_id: "run-1",
    scheduled: false,
    goal: "Find data jobs",
    status: "working",
    stopping: false,
    steps: [],
    answer: null,
    cut_short: null,
    retry_at: null,
    models: [],
    tokens: 0,
    cached_tokens: 0,
    milliseconds: 0,
    created_at: "2026-12-22T10:00:00Z",
    finished_at: null,
    ...changes,
  };
}

describe("a chat while its runs change", () => {
  const first = run({ status: "done", tokens: 5000, finished_at: "2026-12-22T10:00:09Z" });

  it("takes the latest state of a run it has", () => {
    const chat = withRun({ id: "run-1", runs: [run()] }, first);
    expect(chat.runs).toEqual([first]);
  });

  it("adds a run that has just begun at the end", () => {
    const second = run({ id: "run-2", goal: "Why the first one?" });
    expect(withRun({ id: "run-1", runs: [first] }, second).runs).toEqual([first, second]);
  });

  it("is listed under its first goal, with how the last run stands", () => {
    const second = run({ id: "run-2", goal: "Why the first one?", tokens: 1500, created_at: "2026-12-22T10:05:00Z" });
    expect(refOf({ id: "run-1", runs: [first, second] }, new Date("2026-12-22T10:05:02Z"))).toEqual({
      id: "run-1",
      scheduled: false,
      goal: "Find data jobs",
      status: "working",
      questions: 2,
      tokens: 6500,
      created_at: "2026-12-22T10:00:00Z",
      updated_at: "2026-12-22T10:05:02.000Z",
    });
  });
});

describe("what a chat is called", () => {
  it("has the question as its name, or the day when nobody asked", () => {
    expect(titleOf(run())).toBe("Find data jobs");
    expect(titleOf(run({ goal: "Which is better, https://www.acme.example/ad/1?utm=x or www.borealis.example/2?" }))).toBe(
      "Which is better, acme.example or borealis.example?",
    );
    expect(titleOf(run({ scheduled: true, created_at: "2025-12-22T10:00:00Z" }))).toBe("Daily picks, 22 Dec 2025");
  });
});

describe("what a run is up to", () => {
  it("is thinking when no step is under way", () => {
    expect(isThinking(run())).toBe(true);
    expect(isThinking(run({ steps: [step(), step({ status: "failed" })] }))).toBe(true);
    for (const status of ["working", "approved", "waiting"] as const) {
      expect(isThinking(run({ steps: [step(), step({ status })] }))).toBe(false);
    }
    expect(isThinking(run({ status: "done", steps: [step()] }))).toBe(false);
  });

  it("is over once nothing more will come", () => {
    expect((["working", "waiting", "done", "stopped", "failed"] as const).map(isOver)).toEqual([
      false,
      false,
      true,
      true,
      true,
    ]);
  });

  it("has changed the board only after a yes", () => {
    expect(changedBoard([step({ kind: "save_jobs", status: "declined" }), step()])).toBe(false);
    expect(changedBoard([step({ kind: "change_preferences" })])).toBe(false);
    expect(changedBoard([step({ kind: "save_jobs" })])).toBe(true);
    expect(changedBoard([step({ kind: "update_application" })])).toBe(true);
    const job = { id: 7, title: "Data Engineer", company: "Acme" };
    expect(changedBoard([step({ kind: "add_job", jobs: [{ ...job, application_id: null }] })])).toBe(false);
    expect(changedBoard([step({ kind: "add_job", jobs: [{ ...job, application_id: "a7" }] })])).toBe(true);
  });

  it("has just done the steps that weren't done before", () => {
    const [first, second, third] = [1, 2, 3].map((position) => step({ position }));
    const before = run({ steps: [first!, { ...second!, status: "working" }] });
    const now = run({ steps: [first!, second!, { ...third!, status: "waiting" }] });
    expect(justDone(before, now)).toEqual([second]);
    expect(justDone(undefined, now)).toEqual([first, second]);
    expect(justDone(now, now)).toEqual([]);
  });
});

describe("nextHint", () => {
  it("goes on from what the run did", () => {
    expect(nextHint([step()])).toBe("Why is the first one better than the second?");
    const looked = step({ kind: "list_applications" });
    expect(nextHint([looked])).toBe("Which one should I ask about first?");
    expect(nextHint([looked, step({ kind: "draft_cover_letter" })])).toBe("Write it again, but shorter");
    expect(nextHint([looked, step({ kind: "draft_cover_letter", status: "failed" })])).toBe(
      "Which one should I ask about first?",
    );
    expect(nextHint([looked, step({ kind: "prepare_interview" })])).toBe("What should I ask them at the end?");
  });
});

describe("what a run wrote", () => {
  const job = { id: 7, title: "Data Engineer", company: "Acme", application_id: "a7" };
  const letter = step({ kind: "draft_cover_letter", jobs: [job] });

  it("is on the application's page", () => {
    expect(writtenBy(letter)).toMatchObject({ name: "Cover letter", job: "Data Engineer at Acme", href: "/applications/a7#letter" });
    expect(writtenBy({ ...letter, kind: "suggest_cv_changes" })).toMatchObject({ name: "CV", href: "/applications/a7/cv" });
    expect(writtenBy({ ...letter, kind: "prepare_interview" })).toMatchObject({
      name: "Interview questions",
      href: "/applications/a7/interview",
    });
  });

  it("isn't there when nothing came of it, or when the application is gone", () => {
    expect(writtenBy({ ...letter, status: "failed" })).toBeNull();
    expect(writtenBy({ ...letter, jobs: [{ ...job, application_id: null }] })).toBeNull();
    expect(writtenBy(step({ jobs: [job] }))).toBeNull();
  });

  it("counts a letter once, however often the agent wrote it", () => {
    const other = step({ kind: "draft_cover_letter", jobs: [{ ...job, id: 8, application_id: "a8" }] });
    expect(writtenIn([step(), letter, other, letter]).map(({ href }) => href)).toEqual([
      "/applications/a7#letter",
      "/applications/a8#letter",
    ]);
  });
});

describe("answerBlocks", () => {
  it("tells paragraphs and lists apart", () => {
    const text = "These would help most:\n- Kubernetes, in 32 ads\n* Go, in 20 ads\n\n1. Not this one\nGood luck.\n";
    expect(answerBlocks(text)).toEqual([
      "These would help most:",
      ["Kubernetes, in 32 ads", "Go, in 20 ads", "Not this one"],
      "Good luck.",
    ]);
  });

  it("leaves numbers and dashes inside a sentence alone", () => {
    expect(answerBlocks("3 of them are remote.\n-5 degrees is no reason to stay home.")).toEqual([
      "3 of them are remote.",
      "-5 degrees is no reason to stay home.",
    ]);
  });
});

describe("numbers in words", () => {
  it.each([
    [0, "0.1 s"],
    [840, "0.8 s"],
    [9_940, "9.9 s"],
    [9_960, "10 s"],
    [59_400, "59 s"],
    [59_600, "1 min"],
    [125_000, "2 min 5 s"],
  ])("%d ms is %s", (milliseconds, label) => {
    expect(durationLabel(milliseconds)).toBe(label);
  });

  it("counts one and many", () => {
    expect([countOf(1, "step"), countOf(0, "step"), countOf(12345, "token")]).toEqual([
      "1 step",
      "0 steps",
      "12,345 tokens",
    ]);
  });

  it("starts the next day at midnight in UTC, also over the turn of the year", () => {
    expect(nextDay(new Date("2026-12-31T23:59:59Z")).toISOString()).toBe("2027-01-01T00:00:00.000Z");
    expect(nextDay(new Date("2026-12-22T00:00:00Z")).toISOString()).toBe("2026-12-23T00:00:00.000Z");
  });
});
