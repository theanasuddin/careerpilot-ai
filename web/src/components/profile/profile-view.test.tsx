import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { FullProfile, Notice } from "@/lib/api/client";

import { NoticedLink } from "./noticed-link";
import { ProfileView } from "./profile-view";

const api = { GET: vi.fn(), PUT: vi.fn(), POST: vi.fn() };
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));

const job = (title: string, highlights: string[] = []): FullProfile["items"][number] => ({
  id: title.length, kind: "experience", title, organization: "Kuura", location: null, start_date: "2021", end_date: "2022",
  is_current: false, url: null, highlights, on_cv: true, key: title,
});
const PROFILE: FullProfile = {
  email: "mira@example.com", full_name: "Mira Lind", headline: null, city: "Tampere", country: "Finland", phone: null,
  summary: null, links: [], updated_at: "2026-12-24T10:00:00Z", items: [job("Trainee"), job("Data engineer", ["Built it."])],
  skills: [{ slug: "python", name: "Python", group: "Programming languages" }], languages: [{ code: "en", level: "c1" }],
  own_sections: [], stories: [],
};
const found = (key: string, where: string, more: Partial<Notice> = {}): Notice => ({
  key, what: `About ${key}`, why: "Because.", where, do: "Add it", left: false, word: null, meant: [], ...more,
});
const says = (data: unknown) => ({ data, response: new Response() });

let notices: Notice[];
let profile: FullProfile;

async function open(page = <ProfileView />, until = "What people notice") {
  api.GET.mockImplementation((path: string) => Promise.resolve(says(path === "/profile/cv/noticed" ? { notices } : profile)));
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{page}</QueryClientProvider>,
  );
  await screen.findByText(until);
}
const card = () => within(screen.getByRole("region", { name: "What people notice" }));
const headings = () => card().getAllByRole("heading", { level: 3 }).map((heading) => heading.textContent);
const press = (name: string) => fireEvent.click(card().getByRole("button", { name }));
const field = (name: string) => screen.getByRole<HTMLInputElement>("textbox", { name: new RegExp(`^${name}`) });
const hasFocus = (name: string) => waitFor(() => expect(document.activeElement).toBe(field(name)));
const level = () => screen.getByRole<HTMLSelectElement>("combobox", { name: "Your level in Finnish" });

beforeEach(() => {
  vi.clearAllMocks();
  notices = [];
  profile = PROFILE;
  Element.prototype.scrollIntoView = vi.fn();
  window.matchMedia = vi.fn(() => ({ matches: true }) as MediaQueryList);
});
afterEach(cleanup);

describe("what people notice", () => {
  it("shows three things at first, and the rest when asked", async () => {
    notices = ["a", "b", "c", "d", "e"].map((key) => found(key, "skills"));
    await open();
    expect(card().getByText("5 things")).toBeTruthy();
    expect(headings()).toEqual(["About a", "About b", "About c"]);
    press("Show the other 2");
    expect(headings()).toHaveLength(5);
    press("Show fewer");
    expect(headings()).toHaveLength(3);
  });

  it("says when nothing stands out", async () => {
    await open();
    expect(card().getByText("Nothing stands out.")).toBeTruthy();
    expect(card().queryByRole("listitem")).toBeNull();
  });

  it("leaves something as it is, and brings it back", async () => {
    notices = [found("phone", "about-phone"), found("links", "about-links")];
    api.PUT.mockImplementation((_: string, { body }: { body: { key: string; left: boolean } }) => {
      notices = notices.map((notice) => (notice.key === body.key ? { ...notice, left: body.left } : notice));
      return Promise.resolve(says(undefined));
    });
    await open();
    press("Leave it as it is: About phone");
    await waitFor(() => expect(headings()).toEqual(["About links"]));
    expect(document.activeElement?.textContent).toBe("What people notice");
    expect(card().getByRole("status").textContent).toBe("Left as it is.");
    expect(card().getByText("1 thing you left as it is")).toBeTruthy();
    expect(api.PUT).toHaveBeenCalledExactlyOnceWith("/profile/cv/noticed", { body: { key: "phone", left: true } });

    fireEvent.click(card().getByRole("button", { name: "Bring it back: About phone", hidden: true }));
    await waitFor(() => expect(headings()).toEqual(["About phone", "About links"]));
    expect(card().queryByText(/you left/)).toBeNull();
  });

  it("isn't there before there's a CV", async () => {
    profile = { ...PROFILE, items: [], skills: [] };
    await open(<ProfileView />, "Start with your CV");
    expect(screen.queryByText("What people notice")).toBeNull();
  });

  it("is a click away from a CV, with how much there is", async () => {
    notices = [found("a", "skills"), found("b", "skills"), found("c", "skills", { left: true })];
    await open(<NoticedLink />);
    const link = await screen.findByRole("link", { name: "What people notice, 2 things" });
    expect(link.getAttribute("href")).toBe("/profile#noticed");
  });
});

describe("the way to what a finding is about", () => {
  it("goes to a field, a section and the page of the design", async () => {
    notices = [
      found("phone", "about-phone"),
      found("gap", "experience"),
      found("many", "design", { do: "Set a limit" }),
    ];
    await open();
    press("Add it: About phone");
    expect(document.activeElement).toBe(field("Phone"));
    press("Add it: About gap");
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Add a job" }));
    const link = card().getByRole("link", { name: "Set a limit: About many" });
    expect(link.getAttribute("href")).toBe("/documents/design#cv");
  });

  it("adds the language that's missing, and asks for the level", async () => {
    notices = [found("finnish", "languages-fi")];
    await open();
    press("Add it: About finnish");
    expect(document.activeElement).toBe(level());
    fireEvent.change(level(), { target: { value: "a2" } });
    // Nobody has it twice.
    press("Add it: About finnish");
    expect(screen.getAllByLabelText("Language")).toHaveLength(2);
    expect(level().value).toBe("a2");
  });

  it("opens a job at the right place, but never drops what's in another one", async () => {
    notices = [found("empty", "experience-0-points"), found("dates", "experience-1-start_date")];
    await open();
    press("Add it: About empty");
    expect(document.activeElement).toBe(field("What you did"));
    expect(field("Job title").value).toBe("Trainee");
    // Nothing has changed in it, so the other one can open.
    press("Add it: About dates");
    expect(field("Job title").value).toBe("Data engineer");
    expect(document.activeElement).toBe(field("Start"));

    fireEvent.change(field("Job title"), { target: { value: "Senior data engineer" } });
    press("Add it: About empty");
    expect(field("Job title").value).toBe("Senior data engineer");
    expect(screen.getByRole("alert").textContent).toBe("Save this one first, or cancel it.");
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Save" }));

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    press("Add it: About empty");
    expect(field("Job title").value).toBe("Trainee");
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("something they keep off their CV", () => {
  const jobs = () => within(screen.getByRole("region", { name: "Experience" }));
  const choose = async (name: string, what: string) => {
    fireEvent.keyDown(jobs().getByRole("button", { name: `More for ${name}` }), { key: "Enter" });
    fireEvent.click(await screen.findByRole("menuitem", { name: what }));
  };

  beforeEach(() => {
    api.PUT.mockImplementation((path: string, { body }) => {
      const off = path === "/profile/cv/entries";
      const items = off
        ? profile.items.map((item) => (body.keys.includes(item.key) ? { ...item, on_cv: !body.left_out } : item))
        : body.items.map((item: FullProfile["items"][number]) => ({ ...item, kind: "experience", key: item.title }));
      profile = { ...profile, items };
      return Promise.resolve(says(profile));
    });
  });

  it("stays on the profile, and says so", async () => {
    await open();
    await choose("Trainee", "Keep off my CV");
    expect(await jobs().findByText("Not on your CV")).toBeTruthy();
    expect(api.PUT).toHaveBeenLastCalledWith("/profile/cv/entries", { body: { keys: ["Trainee"], left_out: true } });
    expect(jobs().getByText("Trainee is off your CV, and still counts for matches and letters.")).toBeTruthy();
    fireEvent.click(jobs().getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(jobs().queryByText("Not on your CV")).toBeNull());
    expect(jobs().queryByRole("button", { name: "Undo" })).toBeNull();

    await choose("Trainee", "Keep off my CV");
    expect(await jobs().findByText("Not on your CV")).toBeTruthy();
    await choose("Trainee", "Put on my CV");
    await waitFor(() => expect(jobs().queryByText("Not on your CV")).toBeNull());
  });

  it("doesn't come back with a change to it, or when it moves", async () => {
    profile = { ...PROFILE, items: [{ ...job("Trainee"), on_cv: false }, job("Data engineer")] };
    const saved = () => api.PUT.mock.lastCall?.[1].body.items.map((item: { title: string; on_cv: boolean }) => [item.title, item.on_cv]);
    await open();
    fireEvent.click(jobs().getByRole("button", { name: "Edit Trainee" }));
    fireEvent.change(field("Job title"), { target: { value: "Junior engineer" } });
    fireEvent.click(jobs().getByRole("button", { name: "Save" }));
    expect(await jobs().findByText("Junior engineer")).toBeTruthy();
    expect(saved()).toEqual([["Junior engineer", false], ["Data engineer", true]]);
    // The focus goes back to where the form was opened. If that comes late, it closes the menu.
    await waitFor(() => expect(document.activeElement).toBe(jobs().getByRole("button", { name: "Edit Junior engineer" })));
    await choose("Junior engineer", "Move down");
    await waitFor(() => expect(saved()).toEqual([["Data engineer", true], ["Junior engineer", false]]));
    expect(jobs().getByText("Not on your CV")).toBeTruthy();
  });
});

describe("sections of their own", () => {
  const RADIOS = { heading: "Interests", lines: ["Old radios"], on_cv: true };
  const REFEREES = { heading: "References", lines: ["Anna Virtanen, Kuura Oy", "Pekka Korhonen, Loimu"], on_cv: true };
  const saved = (...sections: Omit<FullProfile["own_sections"][number], "key">[]) =>
    sections.map((section) => ({ ...section, key: section.heading }));
  const own = () => within(screen.getByRole("region", { name: "Your own sections" }));
  const names = () => own().queryAllByRole("heading", { level: 3 }).map((heading) => heading.textContent);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

  beforeEach(() => {
    api.PUT.mockImplementation((_: string, { body }: { body: { sections: FullProfile["own_sections"] } }) => {
      profile = { ...profile, own_sections: saved(...body.sections) };
      return Promise.resolve(says(profile));
    });
  });

  it("begin with a heading, and go to the end of the list", async () => {
    await open();
    expect(screen.queryByText("Your own sections")).toBeNull();
    click("Interests");
    expect(field("Heading").value).toBe("Interests");
    await hasFocus("What it says");
    expect(own().getByText(/^One line is enough/)).toBeTruthy();
    expect(screen.queryByRole("textbox", { name: /^(?:Employer|Place)/ })).toBeNull();
    fireEvent.change(field("What it says"), { target: { value: "- Old radios" } });
    click("Save");
    await waitFor(() => expect(names()).toEqual(["Interests"]));
    expect(api.PUT).toHaveBeenLastCalledWith("/profile/sections", { body: { sections: [RADIOS] } });
    // One line is a paragraph, as on the CV.
    expect(own().getByText("Old radios").tagName).toBe("P");

    expect(screen.queryByRole("button", { name: "Interests" })).toBeNull();
    click("References");
    expect(own().getByText(/Ask them first/)).toBeTruthy();
    fireEvent.change(field("What it says"), { target: { value: REFEREES.lines.join("\n") } });
    click("Save");
    await waitFor(() => expect(names()).toEqual(["Interests", "References"]));
    expect(api.PUT).toHaveBeenLastCalledWith("/profile/sections", { body: { sections: [RADIOS, REFEREES] } });
  });

  it("have a heading that none of the others has", async () => {
    profile = { ...PROFILE, own_sections: saved(RADIOS) };
    await open();
    click("Add a section");
    await hasFocus("Heading");
    fireEvent.change(field("Heading"), { target: { value: "interests" } });
    fireEvent.change(field("What it says"), { target: { value: "Chess" } });
    click("Save");
    expect(await screen.findByText("You have one with this heading already.")).toBeTruthy();
    expect(api.PUT).not.toHaveBeenCalled();
    // What's typed isn't lost when they press something else.
    click("References");
    expect(field("What it says").value).toBe("Chess");
    expect(screen.getByText("Save this one first, or cancel it.")).toBeTruthy();
  });

  it("change places, and come back after they were removed", async () => {
    profile = { ...PROFILE, own_sections: saved(RADIOS, REFEREES) };
    await open();
    fireEvent.keyDown(own().getByRole("button", { name: "More for References" }), { key: "Enter" });
    fireEvent.click(await screen.findByRole("menuitem", { name: "Move up" }));
    await waitFor(() => expect(names()).toEqual(["References", "Interests"]));
    for (const name of ["References", "Interests"]) {
      fireEvent.keyDown(own().getByRole("button", { name: `More for ${name}` }), { key: "Enter" });
      fireEvent.click(await screen.findByRole("menuitem", { name: "Remove" }));
      await waitFor(() => expect(names()).not.toContain(name));
    }
    // The last one is gone, and there's still a way back.
    fireEvent.click(own().getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(names()).toEqual(["Interests"]));
  });

  it("are where a finding leads", async () => {
    notices = [found("teh", "own-1-points", { do: "Go there", word: "teh" })];
    profile = { ...PROFILE, own_sections: saved(REFEREES, { ...RADIOS, lines: ["Walks by teh sea"] }) };
    await open();
    press("Go there: About teh");
    const said = field("What it says");
    expect(document.activeElement).toBe(said);
    expect(said.value.slice(said.selectionStart ?? 0, said.selectionEnd ?? 0)).toBe("teh");
  });

  it("don't get in the way of the other lists", async () => {
    await open();
    click("Certificates");
    await hasFocus("Name");
    expect(screen.queryByText("Your own sections")).toBeNull();
    click("Another section");
    expect(field("Heading").value).toBe("");
    expect(screen.queryByRole("button", { name: "Another section" })).toBeNull();
  });
});

describe("a typo", () => {
  const POINT = "Built the API that recieved every order.";
  const typo = found("recieved", "experience-1-points", {
    do: "Go there", word: "recieved", meant: ["received"],
    why: `It's under Data engineer at Kuura: \u201c${POINT}\u201d`,
  });

  beforeEach(() => {
    notices = [typo, found("phone", "about-phone")];
    profile = { ...PROFILE, items: [job("Trainee"), job("Data engineer", [POINT])] };
  });

  it("is selected in its field, for someone who'd rather look first", async () => {
    await open();
    press("Go there: About recieved");
    const points = field("What you did");
    expect(document.activeElement).toBe(points);
    expect(points.value.slice(points.selectionStart ?? 0, points.selectionEnd ?? 0)).toBe("recieved");
  });

  it("goes with one press, from an open form too", async () => {
    api.POST.mockImplementation(() => {
      notices = notices.slice(1);
      profile = { ...PROFILE, items: [job("Trainee"), job("Data engineer", [POINT.replace("recieved", "received")])] };
      return Promise.resolve(says(profile));
    });
    await open();
    press("Go there: About recieved");
    press("Change to \u201creceived\u201d: About recieved");
    expect(await card().findByText("\u201crecieved\u201d is now \u201creceived\u201d.")).toBeTruthy();
    expect(headings()).toEqual(["About phone"]);
    expect(document.activeElement?.textContent).toBe("What people notice");
    expect(field("What you did").value).toBe("Built the API that received every order.");
    const body = { word: "recieved", meant: "received" };
    expect(api.POST).toHaveBeenCalledExactlyOnceWith("/profile/cv/noticed/correct", { body });
  });

  it("is back on the list when that didn't work", async () => {
    const error = { error: { code: "not_found", message: "That word isn't on your profile any more." } };
    api.POST.mockResolvedValue({ error, response: new Response(null, { status: 404 }) });
    await open();
    press("Change to \u201creceived\u201d: About recieved");
    expect(await card().findByText("That word isn't on your profile any more.")).toBeTruthy();
    await waitFor(() => expect(headings()).toEqual(["About recieved", "About phone"]));
    expect(card().queryByText(/is now/)).toBeNull();
  });
});
