import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DesignChoices, DesignPage, DesignPreview, Shorter } from "@/lib/api/client";
import { DESIGN_PAGE, PIECE, PREVIEW } from "@/lib/design.fixture";

import { DesignView } from "./design-view";

const api = { GET: vi.fn(), PUT: vi.fn(), POST: vi.fn(), DELETE: vi.fn() };
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
const address = { params: new URLSearchParams() };
vi.mock("next/navigation", () => ({ useSearchParams: () => address.params }));

const says = (data: unknown) => ({ data, response: new Response() });
const radio = (name: string) => screen.getByRole("radio", { name }) as HTMLInputElement;
const toggle = (name: string) => screen.getByRole("switch", { name }) as HTMLInputElement;
const button = (name: string) => screen.getByRole("button", { name });
const tick = (name: string) => screen.getByRole<HTMLInputElement>("checkbox", { name });
/** What was saved last. */
const kept = () => api.PUT.mock.lastCall?.[1].body as DesignChoices;
const parts = () => within(screen.getByRole("list", { name: "Sections" }));
/** The parts of the CV, from top to bottom, without how much is in them. */
const names = () =>
  parts().getAllByRole("listitem").map((part) => part.textContent.replace(/[\d of]* on your CV$/, "").trim());
/** What the preview was asked for last. */
const asked = () => api.POST.mock.lastCall?.[1].body;
/** What the API says from now on. */
function answer(preview: Partial<DesignPreview>, shorter: Shorter = { pages: 1, spare: [] }) {
  api.POST.mockImplementation((path: string) =>
    Promise.resolve(says(path === "/design/shorter" ? shorter : { ...PREVIEW, ...preview })),
  );
}

async function show(
  preview: Partial<DesignPreview> = {},
  choices: Partial<DesignChoices> = {},
  page: Partial<DesignPage> = {},
  shorter?: Shorter,
) {
  const design = { ...DESIGN_PAGE, choices: { ...DESIGN_PAGE.choices, ...choices }, ...page };
  api.GET.mockImplementation((path: string) => Promise.resolve(says(path === "/design" ? design : { notices: [] })));
  answer(preview, shorter);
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

    fireEvent.click(radio("Shoreline"));
    expect(radio("Inter").checked && radio("Red").checked).toBe(true);
    await waitFor(() => expect(kept()).toEqual({ style: "shoreline" }));
    expect(await screen.findByText("Saved")).toBeTruthy();
    await waitFor(() => expect(asked()).toEqual({ choices: { style: "shoreline" }, show: "cv", application: null }));
  });

  it("asks for one preview when they change several things in a row", async () => {
    await show();
    const size = screen.getByLabelText("Text size");
    for (const value of [1, 2, 3]) fireEvent.change(size, { target: { value } });
    expect(size.getAttribute("aria-valuetext")).toBe("12 pt");
    await waitFor(() => expect(asked().choices.size).toBe(3));
    expect(api.POST).toHaveBeenCalledTimes(2);
  });

  it("says what a file will be called, and leaves the preview alone", async () => {
    await show();
    expect(screen.getByText("Mira-Lind-CV-Kaarnavene-Labs.pdf")).toBeTruthy();
    fireEvent.click(radio("Job and employer"));
    expect(screen.getByText("Mira-Lind-CV-Backend-Developer-Python-Kaarnavene-Labs.pdf")).toBeTruthy();
    await waitFor(() => expect(kept().file_names).toBe("job"));
    expect(await screen.findByText("Saved")).toBeTruthy();
    fireEvent.click(radio("Red"));
    await waitFor(() => expect(asked().choices.colour).toBe("red"));
    expect(asked().choices).not.toHaveProperty("file_names", "job");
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
    expect(names()).toEqual(["Skills", "Work experience", "Education"]);
    fireEvent.click(button("Move Education up"));
    expect(names()).toEqual(["Skills", "Education", "Work experience"]);
    expect(screen.getByText("Education is number 2 of 3 now.")).toBeTruthy();
    fireEvent.click(button("Move Skills up"));
    expect(names()[0]).toBe("Skills");
    fireEvent.click(button("Usual order"));
    expect(names()[1]).toBe("Work experience");
    await waitFor(() => expect(kept().order).toBeNull());
  });

  it("lets them change what a heading says, and gives the usual one back", async () => {
    await show({}, {}, { summary: true });
    expect(names()[0]).toBe("Summary");
    expect(screen.queryByRole("button", { name: "Move Summary up" })).toBeNull();
    fireEvent.click(button("Change the heading Work experience"));
    const field = () => screen.getByRole("textbox", { name: "Heading for Work experience" }) as HTMLInputElement;
    expect(document.activeElement).toBe(field());
    expect(field().value).toBe("Work experience");
    fireEvent.change(field(), { target: { value: "Experience" } });
    fireEvent.submit(field());
    // What we call it stays beside it.
    expect(names()[2]).toBe("Experience Work experience");
    expect(screen.getByText("The heading is Experience now.")).toBeTruthy();
    await waitFor(() => expect(document.activeElement).toBe(button("Change the heading Experience")));
    await waitFor(() => expect(kept().called).toEqual({ en: { experience: "Experience" } }));

    fireEvent.click(button("Change the heading Experience"));
    fireEvent.change(field(), { target: { value: "Something else" } });
    fireEvent.keyDown(field(), { key: "Escape" });
    expect(names()[2]).toBe("Experience Work experience");

    fireEvent.click(button("Change the heading Experience"));
    fireEvent.change(field(), { target: { value: "" } });
    fireEvent.click(button("Done"));
    expect(names()[2]).toBe("Work experience");
    await waitFor(() => expect(kept().called).toBeUndefined());
  });

  it("names their own sections, and leads to the profile for those", async () => {
    const own = ["Interests", "References"].map((name) => ({ ...PIECE, key: name, name }));
    const page = { parts: [...DESIGN_PAGE.parts, "own" as const], pieces: [...DESIGN_PAGE.pieces, ...own] };
    await show({}, {}, { ...page, language: "fi" });
    expect(names()).toEqual([
      "Taidot Skills", "Työkokemus Work experience", "Koulutus Education", "Interests, References Your own sections",
    ]);
    const link = screen.getByRole("link", { name: "Change your own sections on your profile" });
    expect(link.getAttribute("href")).toBe("/profile#own");

    // Only those that are on the CV give it its name.
    api.PUT.mockResolvedValue(says({}));
    fireEvent.click(button("Interests, References Your own sections 2 on your CV"));
    expect(screen.getByText("What's off your CV stays on your profile.")).toBeTruthy();
    fireEvent.click(tick("Interests"));
    expect(await parts().findByRole("button", { name: "References Your own sections 1 of 2 on your CV" })).toBeTruthy();
    fireEvent.click(tick("References"));
    expect(await parts().findByRole("button", { name: "Your own sections 0 of 2 on your CV" })).toBeTruthy();
  });

  it("lets them pick what's on their CV", async () => {
    await show();
    const jobs = () => parts().getByRole("button", { name: /^Work experience/ });
    expect(jobs().getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(jobs());
    expect(jobs().getAttribute("aria-expanded")).toBe("true");
    const list = within(screen.getByRole("group", { name: "What's on your CV: Work experience" }));
    expect(list.getAllByRole("checkbox")).toHaveLength(2);

    api.PUT.mockResolvedValue(says({}));
    fireEvent.click(tick("Intern Halla Labs From 2021"));
    // It shows at once, and the CV gets new pictures when it's saved.
    await waitFor(() => expect(tick("Intern Halla Labs From 2021").checked).toBe(false));
    expect(jobs().textContent).toBe("Work experience  1 of 2 on your CV");
    const saved = (left_out: boolean) => ["/profile/cv/entries", { body: { keys: ["intern"], left_out } }];
    expect(api.PUT.mock.lastCall).toEqual(saved(true));
    await waitFor(() => expect(api.POST).toHaveBeenCalledTimes(2));
    expect(await screen.findByText("Saved")).toBeTruthy();
    expect(kept()).not.toHaveProperty("style");

    fireEvent.click(tick("Intern Halla Labs From 2021"));
    await waitFor(() => expect(api.PUT.mock.lastCall).toEqual(saved(false)));
    await waitFor(() => expect(jobs().textContent).toBe("Work experience  2 on your CV"));
  });

  it("puts the tick back when that wasn't saved, and turns to the CV", async () => {
    address.params = new URLSearchParams("show=letter");
    const turned = vi.spyOn(window.history, "replaceState");
    await show();
    fireEvent.click(parts().getByRole("button", { name: /^Education/ }));
    const error = { error: { code: "not_found", message: "That isn't on your profile any more." } };
    api.PUT.mockResolvedValue({ error, response: new Response(null, { status: 404 }) });
    fireEvent.click(tick("MSc in Computer Science Tampere University"));
    expect(turned).toHaveBeenLastCalledWith(null, "", "/documents/design");
    expect(await screen.findByText("That isn't on your profile any more.")).toBeTruthy();
    await waitFor(() => expect(tick("MSc in Computer Science Tampere University").checked).toBe(true));
  });

  describe("when the CV is too long", () => {
    const TWO: Shorter = {
      pages: 1,
      spare: [
        { key: "intern", why: "Ended more than ten years ago." },
        { key: "msc", why: "Ended more than ten years ago." },
      ],
    };

    beforeEach(() => {
      window.matchMedia = vi.fn(() => ({ matches: true }) as MediaQueryList);
      Element.prototype.scrollIntoView = vi.fn();
    });

    it("says what could go, takes it off and puts it back", async () => {
      await show({ fits: false, crowded: true, pages: ["AAAA", "BBBB"] }, { pages: 1 }, {}, TWO);
      expect(await screen.findByText("Without these it fits on one page:")).toBeTruthy();
      expect(screen.getByText(/that's easy to read\.$/)).toBeTruthy();
      // The reason stands there once for both.
      expect(screen.getAllByText("Ended more than ten years ago.")).toHaveLength(1);
      expect(screen.getByText("Intern").nextSibling?.textContent).toBe("MSc in Computer Science");

      answer({});
      api.PUT.mockResolvedValue(says({}));
      button("Take them off").focus();
      fireEvent.click(button("Take them off"));
      expect(await screen.findByText("Off your CV now, and still on your profile:")).toBeTruthy();
      const both = { keys: ["intern", "msc"] };
      expect(api.PUT.mock.lastCall).toEqual(["/profile/cv/entries", { body: { ...both, left_out: true } }]);
      expect(await screen.findByText("1 page, text at 10.5 pt")).toBeTruthy();
      // It's the same button, so the keyboard stays there.
      expect(document.activeElement).toBe(button("Put them back"));

      answer({ fits: false, crowded: true, pages: ["AAAA", "BBBB"] }, TWO);
      fireEvent.click(button("Put them back"));
      await waitFor(() =>
        expect(api.PUT.mock.lastCall).toEqual(["/profile/cv/entries", { body: { ...both, left_out: false } }]),
      );
      expect(document.activeElement).toBe(radio("1"));
      expect(await screen.findByRole("button", { name: "Take them off" })).toBeTruthy();
    });

    it("says what would make room for larger type, and lets them choose themselves", async () => {
      const one = { ...TWO, spare: TWO.spare.slice(0, 1) };
      await show({ crowded: true, tighter: true, size: 9 }, { pages: 1 }, {}, one);
      expect(await screen.findByText("Without this there's room for larger type:")).toBeTruthy();
      expect(button("Take it off")).toBeTruthy();
      fireEvent.click(button("Choose myself"));
      expect(document.activeElement).toBe(parts().getByRole("button", { name: /^Work experience/ }));
    });

    it("says what else would help when nothing could go", async () => {
      await show({ fits: false, crowded: true, pages: ["AAAA", "BBBB"] }, { pages: 1 });
      expect(await screen.findByText(/Fewer points under your older jobs would help, or one more page\.$/)).toBeTruthy();
      expect(screen.queryByRole("button", { name: /^Take/ })).toBeNull();
    });

    it("goes for two pages when no size of type helps", async () => {
      await show({ pages: ["A", "B", "C", "D"], advice: { pages: null, why: "long" } });
      answer({ fits: false, crowded: true, pages: ["A", "B", "C"] }, { ...TWO, pages: 2 });
      fireEvent.click(button("See what could go"));
      await waitFor(() => expect(document.activeElement).toBe(radio("2")));
      await waitFor(() => expect(kept().pages).toBe(2));
      expect(await screen.findByText("Without these it fits on two pages:")).toBeTruthy();
    });

    it("leaves the CV for one job to its own page", async () => {
      address.params = new URLSearchParams("for=b");
      await show({ pages: ["A", "B", "C", "D"], application: "b", advice: { pages: null, why: "long" } });
      fireEvent.click(button("Choose what stays"));
      expect(document.activeElement).toBe(parts().getByRole("button", { name: /^Work experience/ }));
      expect(api.PUT).not.toHaveBeenCalled();
    });
  });

  describe("the headings of the CV they uploaded", () => {
    const uploaded_headings = { en: { skills: "Technical skills", experience: "Employment", project: "Things I made" } };
    const offer = "The CV you uploaded says “Technical skills” and “Employment”.";

    it("are theirs with one press, and the usual ones come back with another", async () => {
      await show({}, {}, { uploaded_headings });
      // This CV has no projects, so nobody hears of that heading.
      expect(screen.getByText(offer)).toBeTruthy();
      fireEvent.click(button("Use these headings"));
      expect(names().slice(0, 2)).toEqual(["Technical skills Skills", "Employment Work experience"]);
      expect(screen.getByText("The headings are those of the CV you uploaded now.")).toBeTruthy();
      expect(document.activeElement).toBe(screen.getByText("Sections"));
      await waitFor(() => expect(kept().called).toEqual(uploaded_headings));
      expect(screen.queryByText(offer)).toBeNull();

      fireEvent.click(button("Usual headings"));
      expect(names().slice(0, 2)).toEqual(["Skills", "Work experience"]);
      await waitFor(() => expect(kept().called).toBeUndefined());
      expect(screen.getByText(offer)).toBeTruthy();
    });

    it("are left alone once they've changed one themselves, and in another language", async () => {
      await show({}, { called: { en: { skills: "What I use" } } }, { uploaded_headings });
      expect(screen.queryByText(offer)).toBeNull();
      expect(button("Usual headings")).toBeTruthy();
      cleanup();
      await show({}, { language: "fi" }, { uploaded_headings });
      expect(screen.queryByText(offer)).toBeNull();
    });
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
    answer({ size: 9.5, tighter: true });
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
