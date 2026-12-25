import { describe, expect, it } from "vitest";

import type { FullProfile, Invitation } from "@/lib/api/client";

import {
  aloudLabel,
  aRound,
  clockLabel,
  detailsOf,
  detailsSchema,
  endOf,
  googleCalendarUrl,
  inDays,
  inGroups,
  invitationIn,
  lastOf,
  lengthLabel,
  mapUrl,
  nextOf,
  placeName,
  practiceHref,
  practisedLabel,
  readyLabel,
  saysAll,
  thankYou,
  timerLabel,
  toInterviewInput,
  whenLabel,
  withInvitation,
  withoutQuestion,
  withQuestion,
} from "./interviews";
import { anApplication, anInterview, aPreparation, aQuestion, aTry } from "./interviews.fixture";

const now = new Date(2026, 11, 28, 10, 0);

describe("when it is", () => {
  it("says the day, and from when to when", () => {
    expect(whenLabel(anInterview(), now)).toBe("Tomorrow, 13:00 to 14:00");
    expect(whenLabel(anInterview({ on: "2027-01-04", minutes: null }), now)).toBe("Mon 4 Jan 2027, 13:00");
    expect(whenLabel(anInterview({ at: null }), now)).toBe("Tomorrow");
    expect(endOf("23:30", 45)).toBe("00:15");
    expect(clockLabel(anInterview({ at: null }))).toBeNull();
  });

  it("calls the day of a task its last day, and gives it no end", () => {
    const task = anInterview({ kind: "task", at: "17:00", minutes: 120 });
    expect(whenLabel(task, now)).toBe("Due tomorrow, 17:00");
    expect(whenLabel({ ...task, on: "2027-01-04", at: null }, now)).toBe("Due Mon 4 Jan 2027");
  });

  it("counts the days from the day after tomorrow on", () => {
    expect(inDays("2026-12-31", now)).toBe("in 3 days");
    expect(inDays("2026-12-29", now)).toBeNull();
    expect(inDays("2026-12-20", now)).toBeNull();
    expect([30, 60, 75, 120].map(lengthLabel)).toEqual(["30 minutes", "1 hour", "1 hour 15 minutes", "2 hours"]);
  });

  it("knows the next one and the last one", () => {
    const list = [
      anInterview({ id: "a", over: true }),
      anInterview({ id: "b", over: true }),
      anInterview({ id: "c" }),
      anInterview({ id: "d" }),
    ];
    expect([lastOf(list)?.id, nextOf(list)?.id]).toEqual(["b", "c"]);
    expect([lastOf([]), nextOf(list.slice(0, 2))]).toEqual([undefined, undefined]);
  });
});

describe("where it is", () => {
  it("names the place of a call", () => {
    expect(placeName("https://teams.microsoft.com/l/meetup-join/19%3a")).toBe("Microsoft Teams");
    expect(placeName("https://kaarnavene.zoom.us/j/123")).toBe("Zoom");
    expect(placeName("https://www.kaarnavene.example/room")).toBe("kaarnavene.example");
    expect(placeName("Kauppakatu 1, Tampere")).toBe("Kauppakatu 1, Tampere");
    expect(mapUrl("Kauppakatu 1, Tampere")).toContain("query=Kauppakatu%201%2C%20Tampere");
  });

  it("fills in Google Calendar", () => {
    const about = { company: "Kaarnavene Labs", timezone: "Europe/Helsinki", page: "https://x.example/p" };
    const said = new URL(googleCalendarUrl(anInterview({ notes: "Bring an ID." }), about)).searchParams;
    expect(Object.fromEntries(said)).toMatchObject({
      text: "Technical interview, Kaarnavene Labs",
      dates: "20261229T130000/20261229T140000",
      ctz: "Europe/Helsinki",
      details: "With Petra Salo, Team Lead\n\nBring an ID.\n\nYour preparation: https://x.example/p",
    });
    const dates = (more: Parameters<typeof anInterview>[0]) =>
      new URL(googleCalendarUrl(anInterview(more), about)).searchParams.get("dates");
    // The whole day, one that ends after midnight, and a task that's due at a time.
    expect(dates({ at: null })).toBe("20261229/20261230");
    expect(dates({ at: "23:30", minutes: 60 })).toBe("20261229T233000/20261230T003000");
    expect(dates({ kind: "task", at: "17:00", minutes: null })).toBe("20261229T170000/20261229T170000");
  });
});

describe("an invitation", () => {
  const data = (text: string, html = "") => ({ getData: (kind: string) => (kind === "text/html" ? html : text) });

  it("keeps the address behind a link", () => {
    const html = '<p>Hi Mira,</p><p><a href="https://meet.google.com/abc">Join the meeting</a> on Tuesday.</p>';
    expect(invitationIn(data("Hi Mira,\nJoin the meeting on Tuesday.", html))).toBe(
      "Hi Mira,\nJoin the meeting <https://meet.google.com/abc> on Tuesday.",
    );
    // A program that only gives the page.
    expect(invitationIn(data("", html)).trim()).toBe(
      "Hi Mira,\nJoin the meeting <https://meet.google.com/abc> on Tuesday.",
    );
  });

  it("stays as it is without links to add", () => {
    expect(invitationIn(data("See you on Monday at 9."))).toBe("See you on Monday at 9.");
    const known = "Join: https://meet.google.com/abc";
    expect(invitationIn(data(known, `<a href="https://meet.google.com/abc">Join</a>`))).toBe(known);
    expect(invitationIn(data("Write to us", `<a href="mailto:hr@x.example">Write to us</a>`))).toBe("Write to us");
  });

  it("fills in what it says and leaves the rest", () => {
    const typed = { ...detailsOf(null), name: "My talk", notes: "Ask about the team" };
    const said: Invitation = {
      name: null,
      kind: "video",
      moments: [{ on: "2026-12-29", at: "13:00", minutes: 45 }],
      place: "https://meet.google.com/abc",
      people: ["Petra Salo", "Jari Koski"],
      notes: null,
      remarks: [],
    };
    expect(withInvitation(typed, said)).toEqual({
      name: "My talk",
      kind: "video",
      on: "2026-12-29",
      at: "13:00",
      minutes: "45",
      place: "https://meet.google.com/abc",
      people: "Petra Salo\nJari Koski",
      notes: "Ask about the team",
    });
  });
});

describe("the form", () => {
  it("goes to the API and back without a change", () => {
    const input = toInterviewInput(detailsOf(anInterview()));
    expect({ ...input, id: "i1", over: false }).toEqual(anInterview());
    expect(toInterviewInput({ ...detailsOf(null), name: "First call", on: "2026-12-29" })).toEqual({
      name: "First call",
      kind: null,
      on: "2026-12-29",
      at: null,
      minutes: null,
      place: null,
      people: [],
      notes: null,
    });
    // A task has no length: it takes as long as it takes.
    expect(toInterviewInput({ ...detailsOf(anInterview()), kind: "task" }).minutes).toBeNull();
  });

  it("wants a name and a day, and one person on each line", () => {
    const problems = (more: object) => {
      const found = detailsSchema.safeParse({ ...detailsOf(anInterview()), ...more });
      return found.success ? [] : found.error.issues.map(({ message }) => message);
    };
    expect(problems({})).toEqual([]);
    expect(problems({ name: " ", on: "" })).toEqual(["What is it? First call, for example.", "Which day is it?"]);
    expect(problems({ people: "Petra\n".repeat(11) })).toEqual(["There's room for 10 people."]);
    expect(problems({ people: "Petra ".repeat(30) })).toEqual(["Only one person on each line."]);
  });
});

describe("the questions", () => {
  const list = [
    aQuestion("work 1"),
    aQuestion("work 2", { tries: [aTry("t")] }),
    aQuestion("skill", { topic: "skill", ready: true }),
    aQuestion("motive", { topic: "motive" }),
    aQuestion("pay", { topic: "practical", can_practise: false }),
    aQuestion("story 1", { topic: "story" }),
    aQuestion("story 2", { topic: "story" }),
  ];

  it("stand in groups, in the order of the API", () => {
    expect(inGroups(list).map(({ title, questions }) => [title, questions.length])).toEqual([
      ["The work", 3],
      ["You and this job", 1],
      ["The practical side", 1],
      ["How you go about things", 2],
    ]);
    const own = [
      aQuestion("mine", { topic: "own", why: null }),
      aQuestion("theirs", { topic: "own", why: { text: "Borealis asked you this.", where: null } }),
    ];
    expect(inGroups(own).map(({ title }) => title)).toEqual(["Your own", "What others have asked you"]);
  });

  it("make a round of different topics, with those nobody has practised first", () => {
    expect(aRound(list, 3).map(({ id }) => id)).toEqual(["work 1", "motive", "story 1"]);
    expect(aRound(list, 9).map(({ id }) => id)).toEqual(["work 1", "work 2", "motive", "story 1", "story 2"]);
    const ready = list.map((question) => ({ ...question, ready: true }));
    expect(aRound(ready, 2).map(({ id }) => id)).toEqual(["work 1", "skill"]);
    expect(aRound([])).toEqual([]);
  });

  it("know how far someone is", () => {
    expect(readyLabel(list)).toBe("1 of 7 ready");
    expect(readyLabel(list.slice(0, 2))).toBeNull();
    expect([1, 2, 3].map(practisedLabel)).toEqual(["Practised", "Practised twice", "Practised 3 times"]);
    expect(practiceHref("a1", "q1")).toBe("/applications/a1/interview/practice?question=q1");
  });

  it("don't repeat the line of the ad that's in them", () => {
    const line = "You will build and run the pipelines that feed our reports";
    expect(saysAll("Here you'd build and run the pipelines that feed our reports. What comes closest?", line)).toBe(true);
    expect(saysAll("What happens when a pipeline breaks at night?", line)).toBe(false);
  });

  it("find their place in the list", () => {
    const preparation = aPreparation();
    const ids = (more: typeof preparation) => [more.questions, more.for_them].map((each) => each.map(({ id }) => id));
    // One's own comes first, and what to ask them goes last.
    expect(ids(withQuestion(preparation, aQuestion("new", { topic: "own" })))[0]).toEqual(["new", "q1", "q2", "q3"]);
    expect(ids(withQuestion(preparation, aQuestion("t2", { topic: "for_them" })))[1]).toEqual(["t1", "t2"]);
    expect(withQuestion(preparation, aQuestion("q2", { notes: "Mine" })).questions[1]!.notes).toBe("Mine");
    expect(ids(withoutQuestion(withoutQuestion(preparation, "q1"), "t1"))).toEqual([["q2", "q3"], []]);
  });
});

describe("practice", () => {
  it("counts the time", () => {
    expect([5, 65, 180].map(timerLabel)).toEqual(["0:05", "1:05", "3:00"]);
    expect(aloudLabel("word ".repeat(140))).toBe("About 1 min aloud");
    expect(aloudLabel("word ".repeat(200))).toBe("About 1 min 25 s aloud");
    expect(aloudLabel("Three words only")).toBeNull();
  });
});

describe("a thank-you", () => {
  const person = { full_name: "Mira Lind", phone: null } as unknown as FullProfile;
  const write = (more: Parameters<typeof anInterview>[0], about = "") =>
    thankYou(anApplication(), anInterview(more), person, about, now);

  it("thanks those they met for what they talked about", () => {
    const { subject, body } = write({ on: "2026-12-27", people: ["Petra Salo, HR", "Jari Koski"] }, " how you ship. ");
    expect(subject).toBe("Thank you for the interview (Data Engineer)");
    expect(body.split("\n\n")).toEqual([
      "Hello Petra and Jari,",
      "Thank you for your time yesterday. I enjoyed talking about how you ship. I now have a clearer picture of the work, and I'd like to go on with it.",
      "If there's anything else you'd like to know, I'm happy to tell you.",
      "Kind regards,\nMira Lind",
    ]);
  });

  it("names the day when it was longer ago, and nobody when they were many", () => {
    const { body } = write({ on: "2026-12-22", people: ["A B", "C D", "E F"] });
    expect(body).toMatch(/^Hello,\n\nThank you for your time on Tuesday 22 Dec/);
  });
});
