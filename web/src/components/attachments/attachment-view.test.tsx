import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { AttachmentDetail, FullProfile, Spot } from "@/lib/api/client";
import { aFact, anAttachment, CODE } from "@/lib/attachments.fixture";
import { aProfile, aSkill } from "@/lib/profile.fixture";

import { AttachmentView } from "./attachment-view";

const { api, push } = vi.hoisted(() => ({
  api: { GET: vi.fn(), PUT: vi.fn(), POST: vi.fn(), DELETE: vi.fn() },
  push: vi.fn(),
}));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const says = (data: unknown) => Promise.resolve({ data, response: { ok: true, status: 200 } });
/** What the API has. */
let paper: AttachmentDetail;
let profile: FullProfile;
/** A change to the document, which comes back as a whole. */
const change = (more: Partial<AttachmentDetail>) => {
  paper = { ...paper, ...more };
  return says(paper);
};

async function show(more: Partial<AttachmentDetail> = {}, applicationId?: string) {
  paper = anAttachment(more);
  profile = aProfile();
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <AttachmentView id="p1" applicationId={applicationId} />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 1, name: paper.label });
}
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const cards = () => screen.getAllByRole("heading", { level: 2 }).map((each) => each.textContent);
const barNames = () =>
  screen.queryAllByRole("button", { name: /^Bar \d/ }).map((each) => each.getAttribute("aria-label"));

beforeEach(() => {
  vi.resetAllMocks();
  window.matchMedia = vi.fn(() => ({ matches: true }) as MediaQueryList);
  api.GET.mockImplementation((path: string) =>
    says(path === "/profile" ? profile : path.endsWith("/pages/{number}") ? new Blob(["x"], { type: "image/jpeg" }) : paper),
  );
});
afterEach(cleanup);

describe("what a document is", () => {
  it("says how it was sorted, and takes a correction", async () => {
    await show();
    expect(screen.getByText(/^Rules sorted it by its words, and no language model has seen it\./)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Back to documents" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Kind"), { target: { value: "reference" } });
    // What there is to say about it depends on the kind.
    fireEvent.change(screen.getByLabelText("Who it's from"), { target: { value: " Helena Ruusu " } });
    api.PUT.mockImplementation((_, { body }) => change({ ...body, checked: true, label: "Reference letter, Helena Ruusu" }));
    press("Save");
    await screen.findByRole("heading", { level: 1, name: "Reference letter, Helena Ruusu" });
    expect(api.PUT.mock.lastCall?.[1].body).toEqual({
      kind: "reference", title: "Software Developer", issuer: "Helena Ruusu", issued_on: "2026-06",
    });
    // Nothing is left to say, so there's nothing to press.
    expect(screen.queryByRole("button", { name: /^(Save|That's right)$/ })).toBeNull();
    expect(screen.queryByText(/sorted it/)).toBeNull();
  });

  it("is right with one press, and its date needs a year", async () => {
    await show({ read_by: "gpt-oss-20b on Groq" });
    expect(screen.getByText(/^gpt-oss-20b on Groq sorted it by its first page\./)).toBeTruthy();
    expect(screen.getByRole("button", { name: "That's right" })).toBeTruthy();
    fireEvent.change(screen.getByRole("textbox", { name: /^Date/ }), { target: { value: "20" } });
    expect(screen.getByText("Give the year, such as 2024.")).toBeTruthy();
    press("Save");
    expect(api.PUT).not.toHaveBeenCalled();
  });

  it("points out what has a better place", async () => {
    await show({ looks_like: "cv" });
    expect(screen.getByRole("heading", { name: "This looks like a CV" })).toBeTruthy();
    api.PUT.mockImplementation(() => change({ looks_like: null, checked: true }));
    press("It's something else");
    await waitFor(() => expect(screen.queryByRole("heading", { name: "This looks like a CV" })).toBeNull());
  });

  it("leads back to the application they came from", async () => {
    await show({}, "a1");
    expect(screen.getByRole("link", { name: "Back to the application" }).getAttribute("href")).toBe("/applications/a1#pack");
  });

  it("asks before it's deleted", async () => {
    await show();
    press("Delete");
    api.DELETE.mockReturnValue(Promise.resolve({ response: { ok: true, status: 204 } }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/documents#attachments"));
  });
});

describe("what it says that the profile doesn't", () => {
  const skills = ["Kubernetes", "Helm"].map((name) =>
    aFact(`skill:${name}`, { kind: "skill", says: name, yes: `Add ${name}` }),
  );

  it("goes on the profile after a yes, and comes off it again", async () => {
    await show({ facts: [aFact("August 2024 to May 2026"), ...skills] });
    expect(screen.getByText("3 things")).toBeTruthy();
    api.POST.mockImplementation(() => {
      profile = { ...profile, skills: [...profile.skills, aSkill("Helm")] };
      return change({ facts: paper.facts.slice(0, 2) });
    });
    press("Add Helm");
    expect(await screen.findByText("It's on your profile now.")).toBeTruthy();
    expect(api.POST.mock.lastCall?.[1].body).toEqual({ take: ["skill:Helm"], drop: [], bring_back: [] });
    expect(document.activeElement).toBe(screen.getByRole("heading", { name: "For your profile" }));

    api.PUT.mockImplementation(() => says(profile));
    press("Undo");
    await waitFor(() => expect(api.PUT).toHaveBeenCalled());
    expect(api.PUT.mock.calls).toEqual([["/profile/skills", { body: { skills: ["Python", "SQL"] } }]]);
  });

  it("can be left out, all skills at once, and asked for again", async () => {
    await show({ facts: skills });
    api.POST.mockImplementation((_, { body }) => change({ facts: body.drop.length ? [] : skills }));
    press("None of them");
    expect(await screen.findByText("Left out.")).toBeTruthy();
    expect(screen.getByText(/^Nothing in it is missing on/)).toBeTruthy();
    // The profile has nothing to do with that.
    expect(api.GET.mock.calls.some(([path]) => path === "/profile")).toBe(false);
    press("Undo");
    await screen.findByRole("button", { name: "Add Helm" });
    expect(api.POST.mock.lastCall?.[1].body).toEqual({ take: [], drop: [], bring_back: ["skill:Kubernetes", "skill:Helm"] });
  });
});

describe("what nobody needs to see", () => {
  const cover = () => api.PUT.mockImplementation((_, { body }: { body: { bars: Spot[] } }) => change({ bars: body.bars }));

  it("comes before the profile when there's an identity code in it, and goes under a bar", async () => {
    await show({ found: [CODE], facts: [aFact("August 2024 to May 2026")] });
    expect(cards()).toEqual(["What it is", "What nobody needs to see", "For your profile"]);
    expect(screen.getByText("Anyone who gets this file can read your personal identity code.")).toBeTruthy();
    cover();
    press("Cover it");
    expect(await screen.findByText(/^Covered: your personal identity code\./)).toBeTruthy();
    expect(api.PUT.mock.lastCall?.[1].body).toEqual({ bars: [CODE] });
    // The cards stay where they are.
    expect(cards()[1]).toBe("What nobody needs to see");
    press("Show everything again");
    expect(await screen.findByText(/^Anyone who gets this file can read/)).toBeTruthy();
  });

  it("is up to them where no program can read it", async () => {
    await show({ is_read: false, is_scan: true, kind: "other" });
    expect(cards()).toEqual(["What it is", "What nobody needs to see"]);
    expect(screen.getByText(/^Landswell couldn't read this one\. Have a look yourself/)).toBeTruthy();
  });

  it("can be anything they put a bar on, with the keyboard too", async () => {
    await show();
    await screen.findByRole("img", { name: "Page 1 of Work certificate, Tuulikello" });
    cover();
    press("Cover something");
    press("Put a bar on this page");
    press("Put a bar on this page");
    expect(barNames()).toEqual([1, 2].map((each) => `Bar ${each} on page 1, over a place you picked`));
    await waitFor(() => expect(paper.bars).toHaveLength(2));

    const second = screen.getByRole("button", { name: /^Bar 2/ });
    second.focus();
    fireEvent.keyDown(second, { key: "ArrowDown" });
    await waitFor(() => expect(paper.bars[1].top).toBeCloseTo(0.49));
    fireEvent.keyDown(screen.getByRole("button", { name: /^Bar 2/ }), { key: "Delete" });
    await waitFor(() => expect(paper.bars).toHaveLength(1));
    // The keyboard goes on from the one that's left.
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("button", { name: /^Bar 1/ })));
    expect(screen.getByText(/^Covered: 1 place you picked\./)).toBeTruthy();
  });
});
