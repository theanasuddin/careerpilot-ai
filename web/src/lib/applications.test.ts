import { describe, expect, it } from "vitest";

import type { Application, ApplicationEvent } from "@/lib/api/client";

import {
  appliedLabel,
  comingUp,
  dayLabel,
  daysUntil,
  eventTitle,
  followUpDay,
  followUpMessage,
  inOrder,
  isGoodNews,
  lastDay,
  momentLabel,
  papersLabel,
  pastLabel,
  pastPhrase,
  soonPhrase,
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
    expect(followUpDay(new Date(2026, 11, 8), 7)).toBe("2026-12-15");
  });
});

describe("a day that's coming, in a sentence", () => {
  it.each([
    ["2026-12-22", "today"],
    ["2026-12-23", "tomorrow"],
    ["2026-12-24", "on Thursday"],
    ["2026-12-28", "on Monday"],
    // In a week it would be Tuesday again.
    ["2026-12-29", "on 29 Dec"],
    ["2027-01-14", "on 14 Jan 2027"],
  ])("says when %s is", (day, said) => {
    expect(soonPhrase(day, now)).toBe(said);
  });
});

describe("a message to an employer who hasn't answered", () => {
  const job = { title: "Data Engineer", company: { name: "Example Oy" } } as Application["job"];

  it("names the job, the day and the person", () => {
    const person = { full_name: "Mira Laine", phone: "+358 40 000 0000" };
    expect(followUpMessage({ job, applied_on: "2026-12-09" }, person)).toEqual({
      subject: "My application for Data Engineer",
      body: [
        "Hello,",
        "",
        "I applied for the Data Engineer job at Example Oy on 9 December and would like to ask how the hiring is going. I'm still interested, and happy to send anything else that would help.",
        "",
        "Kind regards,",
        "Mira Laine",
        "+358 40 000 0000",
      ].join("\n"),
    });
  });

  it("leaves out what we don't know", () => {
    const { body } = followUpMessage({ job, applied_on: null }, { full_name: "Mira Laine", phone: null });
    expect(body).toContain("I applied for the Data Engineer job at Example Oy and would like to ask");
    expect(body.endsWith("Kind regards,\nMira Laine")).toBe(true);
    expect(followUpMessage({ job, applied_on: null }, undefined).body.endsWith("Kind regards,")).toBe(true);
  });
});

function application(id: string, moved: string, on?: string | null): Application {
  const next = on === undefined ? null : { text: "Call them", on };
  const job = { closed_at: null, closes_on: null };
  return { id, stage: "applied", outcome: null, moved_at: moved, next, job } as unknown as Application;
}

function saved(id: string, closes_on: string | null, more: { closed_at?: string; on?: string } = {}): Application {
  const known = application(id, "2026-12-01T10:00:00Z", more.on);
  return { ...known, stage: "saved", job: { ...known.job, closes_on, closed_at: more.closed_at ?? null } };
}

describe("the CV, the letter and the answers on a card", () => {
  const at = "2026-12-22T10:00:00Z";
  const papers = (more: Partial<Application>) => papersLabel({ stage: "saved", cv: null, letter: null, answers: 0, ...more });

  it("matter until the application is sent", () => {
    const letter = { state: "approved" as const, at };
    const cv = { state: "ready" as const, at };
    expect(papers({ letter })).toBe("Letter ready");
    expect(papers({ letter: { state: "draft", at } })).toBe("Letter drafted");
    expect(papers({ cv, letter })).toBe("CV and letter ready");
    expect(papers({ cv: { state: "open", at }, letter })).toBe("CV started, letter ready");
    expect(papers({ cv })).toBe("CV ready");
    expect(papers({ cv, letter, answers: 2 })).toBe("CV and letter ready, 2 answers");
    expect(papers({ answers: 1 })).toBe("1 answer");
    expect(papers({ stage: "applied", cv, letter, answers: 2 })).toBeNull();
    expect(papers({})).toBeNull();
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
    expect(comingUp(list, 7, now).map(({ application }) => application.id)).toEqual(["late"]);
    expect(comingUp(list, 30, now).map(({ application }) => application.id)).toEqual(["late", "later"]);
  });

  it("counts the last day to apply for a job they've saved", () => {
    const jobs = [
      saved("no date", null),
      saved("in time", "2026-12-28"),
      saved("today", "2026-12-22"),
      saved("too late", "2026-12-21"),
      saved("off their site", "2026-12-24", { closed_at: "2026-12-20T10:00:00Z" }),
      { ...saved("sent", "2026-12-23"), stage: "applied" as const },
    ];
    expect(comingUp(jobs, 7, now)).toMatchObject([
      { application: { id: "today" }, kind: "closing", on: "2026-12-22", text: "Last day to apply" },
      { application: { id: "in time" }, kind: "closing", on: "2026-12-28", text: "Last day to apply" },
    ]);
    expect(lastDay(jobs[1], now)).toBe("2026-12-28");
    expect(lastDay(jobs[3], now)).toBeNull();
  });

  it("lists a step and a last day for the same job", () => {
    const both = saved("both", "2026-12-28", { on: "2026-12-23" });
    expect(comingUp([both], 7, now).map(({ kind, on }) => [kind, on])).toEqual([
      ["step", "2026-12-23"],
      ["closing", "2026-12-28"],
    ]);
    // On the board, whichever comes first counts.
    const soon = saved("soon", "2026-12-24");
    expect(inOrder([soon, both], now).map(({ id }) => id)).toEqual(["both", "soon"]);
  });

  it("puts an interview between the others, with its time", () => {
    const talk = { name: "First call", on: "2026-12-23", at: "09:30" };
    const invited = { ...application("invited", "2026-12-01T10:00:00Z", "2026-12-27"), interview: talk } as Application;
    expect(comingUp([list[3]!, invited], 7, now)).toMatchObject([
      { application: { id: "late" }, kind: "step" },
      { application: { id: "invited" }, kind: "interview", on: "2026-12-23", text: "First call, 09:30" },
      { application: { id: "invited" }, kind: "step", on: "2026-12-27", text: "Call them" },
    ]);
    const someday = { ...invited, interview: { ...talk, at: null } } as Application;
    expect(comingUp([someday], 7, now)[0]!.text).toBe("First call");
    expect(inOrder([list[2]!, invited], now).map(({ id }) => id)).toEqual(["invited", "later"]);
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
