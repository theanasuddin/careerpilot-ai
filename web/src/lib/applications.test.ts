import { describe, expect, it } from "vitest";

import type { Application, ApplicationEvent } from "@/lib/api/client";

import {
  appliedLabel,
  comingUp,
  dayLabel,
  daysUntil,
  eventTitle,
  followUpDay,
  inOrder,
  isGoodNews,
  momentLabel,
  papersLabel,
  pastLabel,
  pastPhrase,
  stageBeforeClosing,
  whereLabel,
} from "./applications";

// A Tuesday, late in the evening, when it's already tomorrow in UTC.
const now = new Date(2026, 11, 22, 23, 30);

describe("days", () => {
  it("counts whole days on the person's own clock", () => {
    expect(daysUntil("2026-12-22", now)).toBe(0);
    expect(daysUntil("2026-12-23", now)).toBe(1);
    expect(daysUntil("2026-12-20", now)).toBe(-2);
    // The clocks change in between.
    expect(daysUntil("2027-04-22", now)).toBe(121);
  });

  it("names the near ones, and gives the others a date", () => {
    expect(["2026-12-21", "2026-12-22", "2026-12-23"].map((day) => dayLabel(day, now))).toEqual([
      "Yesterday",
      "Today",
      "Tomorrow",
    ]);
    expect(dayLabel("2026-12-27", now)).toBe("Sun 27 Dec");
    expect(dayLabel("2027-01-14", now)).toBe("Thu 14 Jan 2027");
    expect(pastLabel("2026-11-21", now)).toBe("21 Nov");
    expect(pastPhrase("2026-11-21", now)).toBe("on 21 Nov");
    expect(pastPhrase("2026-12-21", now)).toBe("yesterday");
  });

  it("says how long ago someone applied", () => {
    expect(appliedLabel("2026-12-22", now)).toBe("Applied today");
    expect(appliedLabel("2026-12-21", now)).toBe("Applied yesterday");
    expect(appliedLabel("2026-12-10", now)).toBe("Applied 12 days ago");
    expect(appliedLabel("2026-11-20", now)).toBe("Applied on 20 Nov");
  });

  it("gives a moment its time of day", () => {
    expect(momentLabel(new Date(2026, 11, 22, 9, 5).toISOString(), now)).toBe("Today, 09:05");
    expect(momentLabel(new Date(2026, 10, 3, 14, 0).toISOString(), now)).toBe("3 Nov, 14:00");
    expect(momentLabel(new Date(2025, 10, 3, 14, 0).toISOString(), now)).toBe("3 Nov 2025, 14:00");
  });

  it("asks again after ten days, when someone is there to answer", () => {
    expect(followUpDay(new Date(2026, 11, 1))).toBe("2026-12-11");
    // The 20th of December is a Sunday.
    expect(followUpDay(new Date(2026, 11, 10))).toBe("2026-12-21");
    // Christmas, and the weekend it runs into.
    expect(followUpDay(new Date(2026, 11, 14))).toBe("2026-12-28");
    expect(followUpDay(new Date(2026, 11, 22))).toBe("2027-01-04");
  });
});

function application(id: string, moved: string, on?: string | null): Application {
  const next = on === undefined ? null : { text: "Call them", on };
  return { id, stage: "applied", outcome: null, moved_at: moved, next } as unknown as Application;
}

describe("the CV and the letter on a card", () => {
  const at = "2026-12-22T10:00:00Z";

  it("matter until the application is sent", () => {
    const letter = { state: "approved" as const, at };
    expect(papersLabel({ stage: "saved", cv: null, letter })).toBe("Letter ready");
    expect(papersLabel({ stage: "saved", cv: null, letter: { state: "draft", at } })).toBe("Letter drafted");
    expect(papersLabel({ stage: "saved", cv: { state: "ready", at }, letter })).toBe("CV and letter ready");
    expect(papersLabel({ stage: "saved", cv: { state: "open", at }, letter })).toBe("CV started, letter ready");
    expect(papersLabel({ stage: "saved", cv: { state: "ready", at }, letter: null })).toBe("CV ready");
    expect(papersLabel({ stage: "applied", cv: { state: "ready", at }, letter })).toBeNull();
    expect(papersLabel({ stage: "saved", cv: null, letter: null })).toBeNull();
  });
});

describe("the order on the board", () => {
  const list = [
    application("old", "2026-12-01T10:00:00Z"),
    application("someday", "2026-12-20T10:00:00Z", null),
    application("later", "2026-12-01T10:00:00Z", "2027-01-14"),
    application("late", "2026-12-01T10:00:00Z", "2026-12-20"),
    application("new", "2026-12-21T10:00:00Z"),
  ];

  it("puts dates first and the latest moves after that", () => {
    expect(inOrder(list).map(({ id }) => id)).toEqual(["late", "later", "new", "someday", "old"]);
  });

  it("finds what's coming up, and what's late", () => {
    expect(comingUp(list, 7, now).map(({ id }) => id)).toEqual(["late"]);
    expect(comingUp(list, 30, now).map(({ id }) => id)).toEqual(["late", "later"]);
  });
});

function moved(stage: ApplicationEvent["stage"], more: Partial<ApplicationEvent> = {}): ApplicationEvent {
  return { id: 1, kind: "stage", stage, outcome: null, text: null, by_agent: false, at: "", edited_at: null, ...more };
}

describe("the history", () => {
  it("says what happened, and which way", () => {
    expect(eventTitle(moved("saved"))).toBe("Saved");
    expect(eventTitle(moved("saved", { by_agent: true }))).toBe("Saved by the agent");
    // The agent wrote it down, and the person did it.
    expect(eventTitle(moved("applied", { by_agent: true }), moved("saved"))).toBe("Applied");
    expect(eventTitle(moved(null, { kind: "note", text: "Call Laura", by_agent: true }))).toBe("Note from the agent");
    expect(eventTitle(moved("interview"), moved("applied"))).toBe("Interview");
    expect(eventTitle(moved("saved"), moved("applied"))).toBe("Moved back to saved");
    expect(eventTitle(moved("closed", { outcome: "no_answer" }), moved("applied"))).toBe("Closed without an answer");
    expect(eventTitle(moved("closed", { outcome: "accepted" }), moved("offer"))).toBe("You took the job");
    expect(eventTitle(moved("interview"), moved("closed", { outcome: "rejected" }))).toBe("Opened again: interview");
    expect(eventTitle(moved(null, { kind: "note", text: "Call Laura" }))).toBe("Note");
  });

  it("knows where an application was before it was closed", () => {
    const closed = moved("closed", { outcome: "rejected" });
    const note = moved(null, { kind: "note" });
    expect(stageBeforeClosing([closed, note, moved("interview"), moved("applied"), moved("saved")])).toBe("interview");
    // It ended one way, and a day later another way.
    expect(stageBeforeClosing([closed, closed, moved("applied"), moved("saved")])).toBe("applied");
  });
});

describe("where a job is", () => {
  it("says how it ended once it's closed", () => {
    expect(whereLabel({ stage: "offer", outcome: null })).toBe("Offer");
    expect(whereLabel({ stage: "closed", outcome: "withdrawn" })).toBe("You withdrew");
  });

  it("is good news from applied on, unless it came to nothing", () => {
    expect(isGoodNews({ stage: "saved", outcome: null })).toBe(false);
    expect(isGoodNews({ stage: "applied", outcome: null })).toBe(true);
    expect(isGoodNews({ stage: "closed", outcome: "rejected" })).toBe(false);
    expect(isGoodNews({ stage: "closed", outcome: "accepted" })).toBe(true);
  });
});
