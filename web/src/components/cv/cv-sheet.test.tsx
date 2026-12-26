import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CvChange, CvForJob, Profile } from "@/lib/api/client";

import { CvSheet } from "./cv-sheet";
import { SuggestionsCard } from "./suggestions-card";

type Options = { onSuccess?: () => void };
const action = () => ({
  mutate: vi.fn<(said?: unknown, options?: Options) => void>(), reset: vi.fn(), isPending: false, error: null, variables: undefined,
});
const actions = { decide: action(), write: action(), leaveOut: action(), suggest: action(), acceptAll: action(), startOver: action() };
vi.mock("@/lib/api/models", () => ({ useModelChoices: () => ({}) }));
vi.mock("@/lib/api/cvs", () => ({
  useDecideOnChange: () => actions.decide,
  useWriteByHand: () => actions.write,
  useLeaveOut: () => actions.leaveOut,
  useSuggestCv: () => actions.suggest,
  useAcceptAllChanges: () => actions.acceptAll,
  useStartCvOver: () => actions.startOver,
}));

beforeEach(() => Object.values(actions).forEach(({ mutate }) => mutate.mockReset()));
afterEach(cleanup);

const LINE = "Built pipelines for 40 shops.";
const NEW_LINE = "Built data pipelines for 40 shops.";
const profile = { full_name: "Mira Lind", city: "Tampere", country: "Finland", phone: null, email: null, links: [] } as unknown as Profile;

function change(id: string, more: Partial<CvChange> = {}): CvChange {
  return {
    id, kind: "line", state: "open", before: [LINE], after: [NEW_LINE],
    diff: [{ kind: "same", text: "Built" }, { kind: "new", text: "data" }, { kind: "same", text: "pipelines for 40 shops." }],
    why: "It names data pipelines, which the ad asks for.", ad: [{ text: "You build data pipelines.", where: "Must have" }],
    doubts: [], by_hand: false, ...more,
  };
}

/** A CV with one job, two lines and a project. `changes` have to name their places. */
function cv(changes: CvChange[] = [], more: Partial<CvForJob> = {}, off: CvForJob["cv"]["not_on_it"] = []): CvForJob {
  const at = (kind: CvChange["kind"]) => changes.find((each) => each.kind === kind);
  const text = (kind: "headline" | "line", now: string) => {
    const there = at(kind);
    return { text: there && there.state !== "skipped" ? (there.after[0] ?? "") : now, change: there?.id ?? null };
  };
  const about = (name: string, wanted: CvChange["kind"]) =>
    changes.find(({ kind, before }) => kind === wanted && before[0] === name)?.id ?? null;
  const on = (name: string) => ({ left_out: about(name, "left_out"), put_on: about(name, "put_on") });
  const isOff = (key: string) => off.some((thing) => thing.key === key);
  const entry = { place: "", when: "", url: null, order: null, left_out: null, put_on: null, lines: [] };
  const project = { ...entry, key: "hsl", title: "Tram delays", ...on("Tram delays") };
  const interests = { key: "own", heading: "Interests", lines: ["Old radios"], ...on("Interests") };
  return {
    status: "ready",
    cv: {
      headline: text("headline", "Data engineer"), summary: { text: "", change: null },
      skills: at("skills")?.after ?? ["Python", "SQL"], skills_change: at("skills")?.id ?? null,
      sections: [
        {
          kind: "experience", heading: "Work experience", order: null,
          entries: [{ ...entry, key: "job", title: "Data engineer", place: "Kuura Retail", order: at("points")?.id ?? null, lines: [text("line", LINE), { text: "Ran Airflow.", change: null }] }],
        },
        ...(isOff("hsl") ? [] : [{ kind: "project" as const, heading: "Projects", order: null, entries: [project] }]),
      ],
      languages: ["Finnish (native)"],
      own_sections: isOff("own") ? [] : [interests],
      not_on_it: off,
      skills_heading: "Skills", languages_heading: "Languages", written: "en", language: "en",
    },
    changes, open: changes.filter(({ state }) => state === "open").length,
    accepted: changes.filter(({ state }) => state === "accepted").length,
    skills_left_out: 0,
    gaps: [], can_write: true, new_wordings: true,
    steps: [{ kind: "read", title: "Read the ad and your CV", status: "done", found: null, changes: [], made_by: null, milliseconds: 10 }],
    made_by: null, problem: null, retry_at: null, left: 7, a_day: 8, updated_at: null, ...more,
  };
}

const sheet = (shown: CvForJob) => <CvSheet applicationId="a" cv={shown} profile={profile} />;
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));

describe("CvSheet", () => {
  it("shows a change in its place, and asks", () => {
    render(sheet(cv([change("x")])));
    expect(screen.getByText("data").tagName).toBe("INS");
    // Read out as two whole sentences.
    expect(screen.getByText(`On your profile: ${LINE} Suggested: ${NEW_LINE}`)).toBeTruthy();
    expect(screen.getByText(/You build data pipelines\./)).toBeTruthy();
    press("Use it");
    expect(actions.decide.mutate).toHaveBeenLastCalledWith({ id: "x", state: "accepted" });
    press("Keep mine");
    expect(actions.decide.mutate).toHaveBeenLastCalledWith({ id: "x", state: "skipped" });
  });

  it("shows what they decided, and the way back", () => {
    const { rerender } = render(sheet(cv([change("x", { state: "accepted" })])));
    expect(screen.getByText(NEW_LINE)).toBeTruthy();
    press("Undo");
    expect(actions.decide.mutate).toHaveBeenLastCalledWith({ id: "x", state: "open" });
    rerender(sheet(cv([change("x", { state: "skipped" })])));
    expect(screen.getByText(LINE)).toBeTruthy();
    press("See the suggestion");
    expect(actions.decide.mutate).toHaveBeenLastCalledWith({ id: "x", state: "open" });
  });

  it("lets them say it in their own words", () => {
    render(sheet(cv([change("x")])));
    press("Edit");
    const field = screen.getByRole("textbox", { name: "This line" });
    expect((field as HTMLTextAreaElement).value).toBe(NEW_LINE);
    fireEvent.change(field, { target: { value: "Built the data pipelines of 40 shops." } });
    fireEvent.keyDown(field, { key: "Enter" });
    // The line is known by what the profile says.
    expect(actions.write.mutate.mock.lastCall?.[0]).toEqual({
      kind: "line", line: LINE, text: "Built the data pipelines of 40 shops.",
    });
    fireEvent.keyDown(field, { key: "Escape" });
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("changes a line that had no suggestion, and leaves it when nothing is different", () => {
    render(sheet(cv()));
    fireEvent.click(screen.getAllByRole("button", { name: "Edit this line" })[1]!);
    press("Save");
    expect(actions.write.mutate).not.toHaveBeenCalled();
    expect(screen.queryByRole("textbox")).toBeNull();
    press("Add a summary");
    fireEvent.change(screen.getByRole("textbox", { name: "Summary" }), { target: { value: "I build pipelines. " } });
    press("Save");
    expect(actions.write.mutate.mock.lastCall?.[0]).toEqual({ kind: "summary", line: "", text: "I build pipelines." });
  });

  it("does without a line or a project, and puts them back", () => {
    const line = change("x", { state: "accepted", by_hand: true, after: [], diff: [] });
    const project = change("p", { kind: "left_out", state: "accepted", before: ["Tram delays"], after: [], diff: [] });
    const { rerender } = render(sheet(cv()));
    press("Leave Tram delays out of this CV");
    expect(actions.leaveOut.mutate.mock.lastCall?.[0]).toEqual({ key: "hsl", leftOut: true });
    rerender(sheet(cv([line, project])));
    expect(screen.getAllByText("Left out of this CV")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: /Tram delays/ })).toBeNull();
    fireEvent.click(screen.getAllByRole("button", { name: "Put it back" })[1]!);
    expect(actions.decide.mutate).toHaveBeenLastCalledWith({ id: "p", state: "skipped" });
  });

  it("does without a section of their own, and puts it back", () => {
    const { rerender } = render(sheet(cv()));
    expect(screen.getByRole("heading", { name: "Interests" })).toBeTruthy();
    press("Leave Interests out of this CV");
    expect(actions.leaveOut.mutate.mock.lastCall?.[0]).toEqual({ key: "own", leftOut: true });
    rerender(sheet(cv([change("own", { kind: "left_out", state: "accepted", before: ["Interests"], after: [], diff: [], by_hand: true })])));
    expect(screen.queryByText("Old radios")).toBeNull();
    press("Put it back");
    expect(actions.decide.mutate).toHaveBeenLastCalledWith({ id: "own", state: "skipped" });
  });

  it("offers what they keep off their CV, when the ad asks for it", () => {
    const offered = (more: Partial<CvChange> = {}) =>
      change("p", { kind: "put_on", before: ["Tram delays"], after: [], diff: [], why: "Only this one shows Kafka, which the ad asks for.", ...more });
    const { rerender } = render(sheet(cv([offered()])));
    expect(screen.getByText("Tram delays isn't on your CV, and could be on this one.")).toBeTruthy();
    expect(screen.getByText("Tram delays").tagName).toBe("INS");
    press("Leave it off");
    expect(actions.decide.mutate).toHaveBeenLastCalledWith({ id: "p", state: "skipped" });
    press("Put it on this one");
    expect(actions.decide.mutate).toHaveBeenLastCalledWith({ id: "p", state: "accepted" });

    rerender(sheet(cv([offered({ state: "accepted" })])));
    expect(screen.getByRole("heading", { name: "Tram delays" })).toBeTruthy();
    expect(screen.getByText("On this CV only")).toBeTruthy();
    // One way to take it off is enough.
    expect(screen.queryByRole("button", { name: /^Leave Tram delays/ })).toBeNull();
    press("Take it off");
    expect(actions.decide.mutate).toHaveBeenLastCalledWith({ id: "p", state: "skipped" });
  });

  it("lists the rest of what's off their CV, and goes to where it lands", () => {
    window.matchMedia = vi.fn(() => ({ matches: true }) as MediaQueryList);
    const scrolled = (Element.prototype.scrollIntoView = vi.fn());
    const off = [{ key: "hsl", name: "Tram delays" }, { key: "own", name: "Interests" }];
    const { rerender } = render(sheet(cv([], {}, off)));
    const list = within(screen.getByRole("region", { name: "On your profile, and not on your CV" }));
    expect(list.getAllByRole("button").map((button) => button.textContent)).toEqual(["Tram delays", "Interests"]);
    // It isn't part of the CV.
    expect(screen.getByRole("article").textContent).not.toMatch(/Tram delays|Interests/);
    press("Put Interests on this CV");
    expect(actions.leaveOut.mutate.mock.lastCall?.[0]).toEqual({ key: "own", leftOut: false });

    const put = change("own", { kind: "put_on", state: "accepted", before: ["Interests"], after: [], diff: [], by_hand: true });
    rerender(sheet(cv([put], {}, off.slice(0, 1))));
    expect(within(document.activeElement as HTMLElement).getByText("Old radios")).toBeTruthy();
    expect(scrolled).toHaveBeenCalledTimes(1);
    expect(screen.getByText("On this CV only")).toBeTruthy();
    rerender(sheet(cv()));
    expect(screen.queryByText("On your profile, and not on your CV")).toBeNull();
  });

  it("explains a new order next to what it moves", () => {
    const points = change("o", { kind: "points", before: ["Ran Airflow.", LINE], after: [LINE, "Ran Airflow."], diff: [], why: "This point shows SQL." });
    const skills = change("s", { kind: "skills", before: ["SQL", "Python"], after: ["Python", "Data pipelines", "SQL"], diff: [], why: null });
    render(sheet(cv([skills, points])));
    expect(screen.getByText("The point below goes first. On your profile it's the second.")).toBeTruthy();
    expect(screen.getByText("Data pipelines").tagName).toBe("INS");
    expect(screen.getByText("Yours:").parentElement?.textContent).toBe("Yours: SQL, Python");
    expect(screen.getAllByRole("button", { name: "Use this order" })).toHaveLength(2);
  });

  it("has its headings in the language they chose, and says which is which", () => {
    const shown = cv();
    const swedish = { skills_heading: "Kompetenser", languages_heading: "Språkkunskaper" };
    render(sheet({ ...shown, cv: { ...shown.cv, ...swedish, written: "fi", language: "sv" } }));
    // What reads the page out needs another voice for each.
    for (const name of ["Kompetenser", "Språkkunskaper"]) {
      expect(screen.getByRole("heading", { name }).lang).toBe("sv");
    }
    expect(screen.getByText(LINE).closest<HTMLElement>("[lang]")?.lang).toBe("fi");
    expect(screen.queryByRole("heading", { name: "Skills" })).toBeNull();
  });

  it("says how many skills their design leaves out", () => {
    render(sheet(cv([], { skills_left_out: 44 })));
    const said = screen.getByRole("link", { name: "your design" });
    expect(said.parentElement?.textContent).toBe("44 more aren't on it, because your design has the best 2.");
    expect(said.getAttribute("href")).toBe("/documents/design?for=a#cv");
  });

  it("keeps still while someone looks for changes", () => {
    render(sheet(cv([change("x")], { status: "writing" })));
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Use it" }).disabled).toBe(true);
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Edit the headline" }).disabled).toBe(true);
  });

  it("keeps the keyboard where it was", () => {
    const { rerender } = render(sheet(cv([change("x")])));
    screen.getByRole("button", { name: "Use it" }).focus();
    rerender(sheet(cv([change("x", { state: "accepted" })])));
    const spot = document.activeElement as HTMLElement;
    expect(within(spot).getByText(NEW_LINE)).toBeTruthy();
  });
});

describe("SuggestionsCard", () => {
  const card = (shown: CvForJob, onShowFirst = vi.fn()) => (
    <SuggestionsCard applicationId="a" cv={shown} onShowFirst={onShowFirst} />
  );

  it("starts with one button", () => {
    render(card(cv([], { status: "none", steps: [] })));
    press("Suggest changes");
    expect(actions.suggest.mutate).toHaveBeenCalled();
    expect(screen.getByText(/7 of 8 left today/)).toBeTruthy();
  });

  it("promises no new wording for a CV that isn't in English", () => {
    render(card(cv([], { status: "none", steps: [], new_wordings: false })));
    expect(screen.getByText(/^You get suggestions for what to put first\. Nothing changes/)).toBeTruthy();
    expect(screen.getByText(/^It leaves your wording alone/)).toBeTruthy();
    expect(screen.queryByText(/^A model reads the ad/)).toBeNull();
  });

  it("offers to use all that need no answer", () => {
    const asks = change("y", { kind: "headline", doubts: ["Is that what this was?"] });
    const skills = change("s", { kind: "skills", before: ["SQL"], after: ["SQL"] });
    const { rerender } = render(card(cv([change("x"), skills])));
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("2 suggestions to look at");
    press("Use all");
    expect(actions.acceptAll.mutate).toHaveBeenCalled();
    rerender(card(cv([change("x"), skills, asks])));
    expect(screen.getByText(/One of them asks you something/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Use the other 2" })).toBeTruthy();
    // One click for one suggestion is what its own button is for.
    rerender(card(cv([change("x")])));
    expect(screen.queryByRole("button", { name: /^Use/ })).toBeNull();
  });

  it("says when it's ready, and when there was nothing to do", () => {
    const { rerender } = render(card(cv([change("x", { state: "accepted" })])));
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("Ready, with 1 change for this job");
    rerender(card(cv([change("x", { state: "skipped" })])));
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("Nothing changed");
    rerender(card(cv()));
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("Nothing to change");
  });

  it("asks before it forgets everything", () => {
    render(card(cv([change("x", { state: "accepted" })])));
    press("Start over");
    expect(actions.startOver.mutate).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Start over with this CV?" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Start over" }));
    expect(actions.startOver.mutate).toHaveBeenCalled();
  });

  it("says why nothing came from a model", () => {
    render(card(cv([], { problem: "models_busy" })));
    expect(screen.getByText(/The free models are all busy/)).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("No suggestions yet");
    press("Try again");
    expect(actions.suggest.mutate).toHaveBeenCalled();
  });

  it("has nothing to work with before there's a profile", () => {
    render(card(cv([], { status: "none", steps: [], can_write: false })));
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByRole("link", { name: "Upload your CV" })).toBeTruthy();
  });
});
