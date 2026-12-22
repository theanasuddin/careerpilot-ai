import { describe, expect, it } from "vitest";

import type { Run, RunStep } from "@/lib/api/client";

import {
  answerBlocks,
  changesOf,
  countOf,
  durationLabel,
  isOver,
  isThinking,
  nextDay,
  refOf,
  withRun,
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
      goal: "Find data jobs",
      status: "working",
      questions: 2,
      tokens: 6500,
      created_at: "2026-12-22T10:00:00Z",
      updated_at: "2026-12-22T10:05:02.000Z",
    });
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

  it("only counts changes that were made", () => {
    expect(changesOf([step({ kind: "save_jobs", status: "declined" }), step()])).toEqual({
      list: false,
      preferences: false,
    });
    expect(changesOf([step({ kind: "save_jobs" }), step({ kind: "change_preferences" })])).toEqual({
      list: true,
      preferences: true,
    });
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
