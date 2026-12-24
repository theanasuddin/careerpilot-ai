import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DocumentDetail, Draft, FullProfile, ReviewedCv } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";

import { ReviewForm } from "./review-form";

type Options = { onError?: (error: unknown) => void };
const apply = { mutate: vi.fn<(cv: ReviewedCv, options: Options) => void>(), isPending: false };
vi.mock("@/lib/api/queries", () => ({ useApplyDocument: () => apply }));

const LINES = ["Mira Lind", "Data engineer, Kuura", "Interests", "Old radios", "References", "Anna Virtanen, Kuura Oy"];
const DRAFT: Draft = {
  full_name: "Mira Lind", headline: null, city: null, country: null, phone: null, summary: null, links: [], unsure: [],
  items: [{
    kind: "experience", title: "Data engineer", organization: "Kuura", location: null, start_date: "2021", end_date: null,
    is_current: true, url: null, highlights: [], lines: { first: 2, last: 2 }, unsure: [],
  }],
  own_sections: [
    { heading: "Interests", lines: ["Old radios"], spot: { first: 3, last: 4 } },
    { heading: "References", lines: ["Anna Virtanen, Kuura Oy"], spot: { first: 5, last: 6 } },
  ],
  skills: ["Python"],
  languages: [{ code: "en", level: "c1" }],
};
let read = 0;
const onShowLines = vi.fn();

function show(draft: Draft = DRAFT, profile?: FullProfile) {
  // What they typed is kept for each time a CV was read.
  const document = { id: "a", read_at: `${++read}`, lines: LINES } as unknown as DocumentDetail;
  render(<ReviewForm document={document} draft={draft} profile={profile} onShowLines={onShowLines} onSaved={vi.fn()} />);
}
const own = () => within(screen.getByRole("region", { name: "Your own sections" }));
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const field = (name: string) => screen.getByRole<HTMLTextAreaElement>("textbox", { name });
const sent = () => apply.mutate.mock.lastCall?.[0];

beforeEach(() => {
  vi.clearAllMocks();
  Element.prototype.scrollIntoView = vi.fn();
  window.matchMedia = vi.fn(() => ({ matches: true }) as MediaQueryList);
});
afterEach(cleanup);

describe("sections of their own in a CV", () => {
  it("come along, apart from the jobs", async () => {
    show();
    expect(own().getAllByRole("heading", { level: 3 }).map((each) => each.textContent)).toEqual(["Interests", "References"]);
    fireEvent.click(own().getByRole("button", { name: "Lines 5 to 6 of your CV" }));
    expect(onShowLines).toHaveBeenLastCalledWith({ first: 5, last: 6 });

    press("Edit References");
    fireEvent.change(field("What it says"), { target: { value: "Available on request" } });
    press("Done");
    await waitFor(() => expect(screen.queryByRole("textbox", { name: "What it says" })).toBeNull());
    press("Save as my profile");
    await waitFor(() => expect(sent()).toBeTruthy());
    expect(sent()?.own_sections).toEqual([
      { heading: "Interests", lines: ["Old radios"], on_cv: true },
      { heading: "References", lines: ["Available on request"], on_cv: true },
    ]);
    expect(sent()?.items.map(({ kind, title }) => [kind, title])).toEqual([["experience", "Data engineer"]]);
  });

  it("can be added to a CV that has none", async () => {
    show({ ...DRAFT, own_sections: [] });
    expect(screen.queryByText("Your own sections")).toBeNull();
    press("Interests");
    // Nothing gets lost on the way to the profile.
    press("Save as my profile");
    expect(await screen.findByText(/You're still editing an entry/)).toBeTruthy();
    expect(apply.mutate).not.toHaveBeenCalled();
    fireEvent.change(field("What it says"), { target: { value: "Chess" } });
    press("Done");
    await waitFor(() => expect(own().getByText("Chess")).toBeTruthy());
    press("Save as my profile");
    await waitFor(() => expect(sent()?.own_sections).toEqual([{ heading: "Interests", lines: ["Chess"], on_cv: true }]));
  });

  it("show what the API has against them", async () => {
    show();
    press("Save as my profile");
    await waitFor(() => expect(apply.mutate).toHaveBeenCalled());
    const error = new ApiError(422, "invalid_input", "Some fields need fixing.", {
      "own_sections.1.lines.0": "That's too long.",
      "items.0.title": "That's too short.",
    });
    apply.mutate.mock.lastCall?.[1].onError?.(error);
    expect(await own().findByText("Edit this entry. That's too long.")).toBeTruthy();
    expect(screen.getByText("Edit this entry. That's too short.")).toBeTruthy();
  });
});

describe("a new CV", () => {
  const now = (on_cv: boolean) =>
    ({ items: [], own_sections: [{ heading: "Interests", lines: ["Chess"], on_cv }], skills: [{ slug: "go" }] }) as unknown as FullProfile;

  it.each([
    [true, false],
    [false, true],
  ])("replaces the profile, but not what's kept off the CV", async (isOnCv, stays) => {
    show(DRAFT, now(isOnCv));
    press("Save as my profile");
    const dialog = await screen.findByRole("dialog", { name: "Replace your profile?" });
    expect(dialog.textContent?.includes("Only what you keep off your CV stays.")).toBe(stays);
  });
});
