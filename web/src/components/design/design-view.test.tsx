import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DesignChoices, DesignPage, DesignPreview } from "@/lib/api/client";
import { DESIGN_PAGE, PREVIEW } from "@/lib/design.fixture";

import { DesignView } from "./design-view";

const api = { GET: vi.fn(), PUT: vi.fn(), POST: vi.fn(), DELETE: vi.fn() };
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
const address = { params: new URLSearchParams() };
vi.mock("next/navigation", () => ({ useSearchParams: () => address.params }));

const says = (data: unknown) => ({ data, response: new Response() });
const radio = (name: string) => screen.getByRole("radio", { name }) as HTMLInputElement;
const toggle = (name: string) => screen.getByRole("switch", { name }) as HTMLInputElement;
const button = (name: string) => screen.getByRole("button", { name });
/** What was saved last. */
const kept = () => api.PUT.mock.lastCall?.[1].body as DesignChoices;
/** The parts of the CV, from top to bottom. */
const parts = () => within(screen.getByRole("list", { name: "Sections" })).getAllByRole("listitem");
/** What the preview was asked for last. */
const asked = () => api.POST.mock.lastCall?.[1].body;

async function show(
  preview: Partial<DesignPreview> = {},
  choices: Partial<DesignChoices> = {},
  page: Partial<DesignPage> = {},
) {
  const design = { ...DESIGN_PAGE, choices: { ...DESIGN_PAGE.choices, ...choices }, ...page };
  api.GET.mockImplementation((path: string) => Promise.resolve(says(path === "/design" ? design : { notices: [] })));
  api.POST.mockResolvedValue(says({ ...PREVIEW, ...preview }));
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <DesignView />
    </QueryClientProvider>,
  );
  await screen.findAllByRole("img", { name: /CV|letter/ });
}

beforeEach(() => {
  vi.clearAllMocks();
  address.params = new URLSearchParams();
  api.PUT.mockImplementation((_: string, { body }: { body: DesignChoices }) => Promise.resolve(says(body)));
});
afterEach(cleanup);

describe("DesignView", () => {
  it("shows what they have, and saves every choice", async () => {
    await show();
    expect(radio("Classic").checked && radio("Latin Modern").checked && radio("Black").checked).toBe(true);
    expect(screen.getByRole("img", { name: "The CV" }).getAttribute("src")).toBe("data:image/png;base64,AAAA");
    expect(screen.getByText("1 page, text at 10.5 pt")).toBeTruthy();

    fireEvent.click(radio("Pilot"));
    expect(radio("Inter").checked && radio("Red").checked).toBe(true);
    await waitFor(() => expect(kept()).toEqual({ style: "pilot" }));
    expect(await screen.findByText("Saved")).toBeTruthy();
    await waitFor(() => expect(asked()).toEqual({ choices: { style: "pilot" }, show: "cv", application: null }));
  });

  it("asks for one preview when they change several things in a row", async () => {
    await show();
    const size = screen.getByLabelText("Text size");
    for (const value of [1, 2, 3]) fireEvent.change(size, { target: { value } });
    expect(size.getAttribute("aria-valuetext")).toBe("12 pt");
    await waitFor(() => expect(asked().choices.size).toBe(3));
    expect(api.POST).toHaveBeenCalledTimes(2);
  });

  it("says what isn't the style's own, and undoes it", async () => {
    await show({}, { colour: "red", pages: 1 });
    expect(screen.getByText("You changed the colour. That stays when you pick another style.")).toBeTruthy();
    fireEvent.click(button("Undo that"));
    expect(radio("Black").checked).toBe(true);
    expect(radio("1").checked).toBe(true);
    expect(screen.queryByRole("button", { name: "Undo that" })).toBeNull();
  });

  it("offers small capitals only where the typeface has them", async () => {
    await show();
    expect(radio("Small capitals").checked).toBe(true);
    fireEvent.click(radio("Inter"));
    expect(screen.queryByRole("radio", { name: "Small capitals" })).toBeNull();
    expect(radio("Capitals").checked).toBe(true);
  });

  it("moves a part of the CV, and says where it is now", async () => {
    await show();
    expect(parts().map((part) => part.textContent)).toEqual(["Skills", "Work experience", "Education"]);
    fireEvent.click(button("Move Education up"));
    expect(parts().map((part) => part.textContent)).toEqual(["Skills", "Education", "Work experience"]);
    expect(screen.getByText("Education is number 2 of 3 now.")).toBeTruthy();
    fireEvent.click(button("Move Skills up"));
    expect(parts()[0]!.textContent).toBe("Skills");
    fireEvent.click(button("Usual order"));
    expect(parts()[1]!.textContent).toBe("Work experience");
    await waitFor(() => expect(kept().order).toBeNull());
  });

  it("lets them change what a heading says, and gives the usual one back", async () => {
    await show({}, {}, { summary: true });
    expect(parts()[0]!.textContent).toBe("Summary");
    expect(screen.queryByRole("button", { name: "Move Summary up" })).toBeNull();
    fireEvent.click(button("Change the heading Work experience"));
    const field = () => screen.getByRole("textbox", { name: "Heading for Work experience" }) as HTMLInputElement;
    expect(document.activeElement).toBe(field());
    expect(field().value).toBe("Work experience");
    fireEvent.change(field(), { target: { value: "Experience" } });
    fireEvent.submit(field());
    // What we call it stays beside it.
    expect(parts()[2]!.textContent).toBe("ExperienceWork experience");
    expect(screen.getByText("The heading is Experience now.")).toBeTruthy();
    await waitFor(() => expect(document.activeElement).toBe(button("Change the heading Experience")));
    await waitFor(() => expect(kept().called).toEqual({ en: { experience: "Experience" } }));

    fireEvent.click(button("Change the heading Experience"));
    fireEvent.change(field(), { target: { value: "Something else" } });
    fireEvent.keyDown(field(), { key: "Escape" });
    expect(parts()[2]!.textContent).toBe("ExperienceWork experience");

    fireEvent.click(button("Change the heading Experience"));
    fireEvent.change(field(), { target: { value: "" } });
    fireEvent.click(button("Done"));
    expect(parts()[2]!.textContent).toBe("Work experience");
    await waitFor(() => expect(kept().called).toBeUndefined());
  });

  it("names their own sections, and leads to the profile for those", async () => {
    await show({}, {}, { parts: [...DESIGN_PAGE.parts, "own"], own: ["Interests", "References"], language: "fi" });
    expect(parts().map((part) => part.textContent)).toEqual([
      "TaidotSkills", "TyökokemusWork experience", "KoulutusEducation", "Interests, ReferencesYour own sections",
    ]);
    const link = screen.getByRole("link", { name: "Change your own sections on your profile" });
    expect(link.getAttribute("href")).toBe("/profile#own");
  });

  it("has the headings in the language of the profile, until they pick another", async () => {
    await show({}, {}, { language: "fi" });
    expect(radio("Finnish").checked).toBe(true);
    // No word is cut in two, and Finnish has long ones.
    expect(screen.getByText(/Long words can leave gaps then/)).toBeTruthy();
    fireEvent.click(radio("English"));
    expect(radio("English").checked).toBe(true);
    await waitFor(() => expect(kept().language).toBe("en"));
    fireEvent.click(radio("Finnish"));
    await waitFor(() => expect(kept().language).toBeNull());
  });

  it("turns to the letter for what only letters have", async () => {
    const turned = vi.spyOn(window.history, "replaceState");
    await show();
    fireEvent.click(toggle("Signature"));
    expect(turned).toHaveBeenLastCalledWith(null, "", "/documents/design?show=letter");
    fireEvent.click(toggle("Lines at the headings"));
    expect(turned).toHaveBeenCalledTimes(1);
  });

  it("shows the documents of an application, and leads back to it", async () => {
    address.params = new URLSearchParams("for=b&show=letter");
    await show({ title: "Mira Lind, cover letter, Tuulikello Energy", application: "b" });
    expect(asked()).toEqual({ choices: { style: "classic" }, show: "letter", application: "b" });
    expect(screen.getByRole("link", { name: "Back to the application" }).getAttribute("href")).toBe("/applications/b");
    expect(screen.getByRole("link", { name: "Go to this letter" }).getAttribute("href")).toBe("/applications/b");
  });

  it("suggests how many pages would suit them, and leaves it to them", async () => {
    await show({ pages: ["AAAA", "BBBB"], advice: { pages: 1, why: "uploaded" } });
    expect(radio("As needed").checked).toBe(true);
    expect(screen.getByText(/^We suggest one page\./)).toBeTruthy();
    api.POST.mockResolvedValue(says({ ...PREVIEW, size: 9.5, tighter: true }));
    fireEvent.click(button("Make it one page"));
    expect(radio("1").checked).toBe(true);
    await waitFor(() => expect(kept().pages).toBe(1));
    expect(await screen.findByText("1 page, text at 9.5 pt")).toBeTruthy();
    expect(screen.queryByText(/^We suggest/)).toBeNull();
    fireEvent.click(radio("As needed"));
    await waitFor(() => expect(kept().pages).toBeNull());
  });

  it("says when a CV is too long for the pages they want", async () => {
    await show({ fits: false, pages: ["AAAA", "BBBB", "CCCC"] }, { pages: 2 });
    expect(screen.getByText(/^It's too long for two pages, even/)).toBeTruthy();
    expect(screen.getByRole("img", { name: "Page 3 of the CV" })).toBeTruthy();
  });

  it("lets a CV name fewer skills, when there are many", async () => {
    await show({}, {}, { skills: 64 });
    const counts = within(screen.getByRole("radiogroup", { name: "How many skills" }));
    expect(counts.getAllByRole("radio").map((each) => (each as HTMLInputElement).checked)).toEqual([true, false, false, false]);
    expect(screen.getByText(/^You have 64\. We suggest 30 at most\./)).toBeTruthy();
    fireEvent.click(counts.getByRole("radio", { name: "30" }));
    await waitFor(() => expect(kept().most_skills).toBe(30));
    fireEvent.click(counts.getByRole("radio", { name: "All" }));
    await waitFor(() => expect(kept().most_skills).toBeNull());
    cleanup();
    await show();
    expect(screen.queryByText("How many skills")).toBeNull();
  });

  it("says that the made-up person is made up", async () => {
    await show({ example: true });
    expect(screen.getByText(/^This is Mira Lind, who's made up/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Download PDF" })).toBeNull();
  });

  it("says why there's no preview, and tries again", async () => {
    await show();
    const error = { code: "daily_limit", message: "That was preview or PDF number 300 today." };
    api.POST.mockResolvedValueOnce({ error: { error }, response: new Response(null, { status: 429 }) });
    fireEvent.click(radio("Charter"));
    expect(await screen.findByText(error.message)).toBeTruthy();
    await act(async () => fireEvent.click(button("Try again")));
    expect(await screen.findByRole("img", { name: "The CV" })).toBeTruthy();
  });
});
