import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, createEvent, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { FoundAd, Look } from "@/lib/api/client";

import { AddJobView } from "./add-job-view";

const { api, push, address, demo } = vi.hoisted(() => ({
  api: { POST: vi.fn(), PUT: vi.fn() },
  push: vi.fn(),
  address: { params: new URLSearchParams() },
  demo: { on: false },
}));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), useSearchParams: () => address.params }));
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: () => demo.on }));

const LINK = "https://jobs.kaarnavene.example/ad/1";
const TEXT = "Kaarnavene Labs is looking for a backend developer in Tampere. ".repeat(8).trim();
const FACTS = {
  title: "Backend Developer",
  company: "Kaarnavene Labs",
  location: "Tampere, Finland",
  work_mode: "hybrid",
  employment_type: null,
  published_on: "2026-12-20",
  closes_on: "2027-01-17",
  salary: null,
  contacts: [],
  html: "<p>We build software.</p><ul><li>Good English</li></ul>",
} as const;
const AD: FoundAd = {
  ...FACTS,
  contacts: [],
  closing_text: "Apply by 17 January 2027.",
  salary_text: null,
  closed: false,
};
const NOTHING: Look = { ad: null, job: null, url: null, why: null, said: null, jobs: [], copied_by: null };

/** What the API says, one answer after the other. */
function answers(...looks: Partial<Look>[]) {
  for (const look of looks) {
    api.POST.mockResolvedValueOnce({ data: { ...NOTHING, ...look }, response: new Response() });
  }
}
const says = (data: unknown) => ({ data, response: new Response() });

function show(search = "") {
  address.params = new URLSearchParams(search);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AddJobView />
    </QueryClientProvider>,
  );
}
const box = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: /^(A link|The text of the ad)/ });
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const field = (name: RegExp) => screen.getByLabelText<HTMLInputElement>(name);
const found = () => screen.findByRole("heading", { name: "Check what we found" });
const asked = () => api.POST.mock.calls.map(([path, { body }]) => [path, body]);

function paste(text: string, html = "", files: File[] = []) {
  const clipboardData = { files, getData: (kind: string) => (kind === "text/html" ? html : text) };
  const event = createEvent.paste(box(), { clipboardData });
  fireEvent(box(), event);
  return event;
}

beforeEach(() => {
  vi.resetAllMocks();
  demo.on = false;
  window.matchMedia = () => ({ matches: true }) as MediaQueryList;
  history.replaceState(null, "", "/jobs/add");
});
afterEach(cleanup);

describe("adding a job", () => {
  it("looks at a link as soon as it's pasted, and adds what the person agrees with", async () => {
    show();
    answers({ ad: AD, url: LINK });
    expect(paste(LINK).defaultPrevented).toBe(true);
    await waitFor(async () => expect(document.activeElement).toBe(await found()));
    expect(asked()).toEqual([["/jobs/look", { text: LINK, html: null }]]);
    expect(screen.getByText(/^From jobs\.kaarnavene\.example\./)).toBeTruthy();
    expect(screen.getByText("The ad says: “Apply by 17 January 2027.”")).toBeTruthy();

    fireEvent.change(field(/^Salary/), { target: { value: "5000 €/kk" } });
    api.POST.mockResolvedValueOnce(says({ id: 12 }));
    press("Add this job");
    await waitFor(() => expect(push).toHaveBeenCalledExactlyOnceWith("/jobs/12"));
    expect(asked()[1]).toEqual(["/jobs", { ...FACTS, salary: "5000 €/kk", url: LINK }]);
    expect(screen.getByRole("button", { name: "Adding" })).toHaveProperty("disabled", true);
  });

  it("asks for what the ad doesn't say", async () => {
    show();
    answers({ ad: { ...AD, company: null } });
    paste(TEXT, `<p>${TEXT}</p>`);
    await found();
    expect(asked()[0]).toEqual(["/jobs/look", { text: TEXT, html: `<p>${TEXT}</p>` }]);
    expect(screen.getByText("We couldn't tell from the ad.")).toBeTruthy();
    press("Add this job");
    expect(await screen.findByText("Add the employer.")).toBeTruthy();
    expect(api.POST).toHaveBeenCalledOnce();
  });

  it("opens a job that's here already", async () => {
    show();
    answers({ job: { id: 7 } as Look["job"], url: LINK });
    paste(LINK);
    await waitFor(() => expect(push).toHaveBeenCalledExactlyOnceWith("/jobs/7"));
  });

  it("puts it on the board when they came from there", async () => {
    show("to=board");
    expect(screen.getByRole("link", { name: "Back to your board" })).toBeTruthy();
    answers({ job: { id: 7 } as Look["job"], url: LINK });
    api.PUT.mockResolvedValue(says({ id: "abc", stage: "saved" }));
    api.POST.mockResolvedValue(says({ id: "abc", stage: "saved" }));
    paste(LINK);
    await waitFor(() => expect(push).toHaveBeenCalledExactlyOnceWith("/applications/abc"));
  });

  it("keeps the link when a site turns it away, and asks for the text", async () => {
    show();
    answers({ url: LINK, why: "refused", said: "jobs.kaarnavene.example doesn't let Landswell read this page." }, { ad: AD });
    paste(LINK);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/read this page\. Open the ad yourself, copy all of its text and paste it here\.$/);
    expect(box().labels?.[0].textContent).toBe("The text of the ad on jobs.kaarnavene.example");
    expect([box().value, document.activeElement]).toEqual(["", box()]);
    paste(TEXT);
    await found();
    expect(field(/^Link to the ad/).value).toBe(LINK);
    expect(screen.getByText(/^From the text you gave us\./)).toBeTruthy();
  });

  it("lets them pick a job from a list, one after the other", async () => {
    show();
    const jobs = ["Backend", "Frontend"].map((title) => ({ title, url: `${LINK}/${title}` }));
    answers(
      { url: LINK, why: "list", said: "That page lists several jobs. Which one do you mean?", jobs },
      { url: `${LINK}/Backend`, why: "gone", said: "It's gone." },
      { url: `${LINK}/Frontend`, ad: AD },
      { url: LINK, why: "by_hand", said: "LinkedIn doesn't let programs read its ads." },
    );
    paste(LINK);
    await screen.findByRole("heading", { name: "Which job do you mean?" });
    expect(screen.queryByRole("alert")).toBeNull();
    press("Backend");
    expect((await screen.findByRole("alert")).textContent).toBe("It's gone.");
    press("Frontend");
    await found();
    press("Back to the list");
    expect(await screen.findByRole("button", { name: "Backend" })).toBeTruthy();
    // The list goes along, because some sites have the whole ads only there.
    expect(asked().map(([, { text, listed_on }]) => [text, listed_on ?? null])).toEqual([
      [LINK, null],
      [`${LINK}/Backend`, LINK],
      [`${LINK}/Frontend`, LINK],
    ]);
    // Something else in the box is about another ad.
    fireEvent.change(box(), { target: { value: "https://www.linkedin.com/jobs/view/1" } });
    press("Read the ad");
    await screen.findByRole("alert");
    expect(screen.queryByRole("heading", { name: "Which job do you mean?" })).toBeNull();
  });

  it("gives the text back to change it, with what's on the form above it", async () => {
    show();
    answers({ ad: AD, url: LINK }, { ad: AD });
    paste(LINK);
    await found();
    press("Change the text");
    expect(box().value).toBe("Backend Developer\nKaarnavene Labs\nTampere, Finland\n\nWe build software.\n\n- Good English");
    press("Read the ad");
    await found();
    expect(field(/^Link to the ad/).value).toBe(LINK);
    press("Start again");
    expect([box().value, box().labels?.[0].textContent]).toEqual(["", "A link, or the whole text of an ad"]);
  });

  it("says when a job is over, and when they may have it already", async () => {
    show();
    const same = { id: 3, title: "Backend Developer", company: { name: "Kaarnavene Labs" }, listed_at: "2026-12-01T10:00:00Z" };
    answers({ ad: { ...AD, closed: true }, job: same as Look["job"] });
    paste(TEXT);
    await found();
    expect(screen.getByRole("link", { name: "Backend Developer at Kaarnavene Labs" }).getAttribute("href")).toBe("/jobs/3");
    expect(screen.getByText(/doesn't seem to be open any more/)).toBeTruthy();
    expect(push).not.toHaveBeenCalled();
  });

  it("can be stopped", async () => {
    show();
    api.POST.mockReturnValueOnce(new Promise(() => {}));
    paste(LINK);
    expect(await screen.findByText("Opening jobs.kaarnavene.example")).toBeTruthy();
    expect(box().disabled).toBe(true);
    press("Stop");
    await waitFor(() => expect(box().disabled).toBe(false));
    expect(box().value).toBe(LINK);
  });

  it("says what's wrong with a file before it's sent", async () => {
    show();
    fireEvent.drop(screen.getByRole("region", { name: "A link, or the whole text of an ad" }), {
      dataTransfer: { files: [new File(["a"], "a.pdf"), new File(["b"], "b.pdf")], getData: () => "" },
    });
    expect(await screen.findByText("Add one file at a time. Only pictures can come together.")).toBeTruthy();
    expect(api.POST).not.toHaveBeenCalled();
  });

  it("sends a file as it is, and opens a link that was saved as one", async () => {
    show();
    const pdf = new File(["%PDF-1.7"], "ad.pdf", { type: "application/pdf" });
    answers({ ad: AD }, { ad: AD, url: LINK });
    fireEvent.change(document.querySelector('input[type="file"]')!, { target: { files: [pdf] } });
    await found();
    expect(screen.getByText(/^From ad\.pdf\./)).toBeTruthy();
    expect(asked()[0]).toEqual(["/jobs/look/files", { files: [pdf] }]);
    expect(api.POST.mock.calls[0][1].bodySerializer().getAll("files")).toEqual([pdf]);
    press("Start again");
    const saved = new File([`[InternetShortcut]\nURL=${LINK}`], "ad.url");
    fireEvent.change(document.querySelector('input[type="file"]')!, { target: { files: [saved] } });
    await found();
    expect(asked()[1][0]).toBe("/jobs/look");
  });
});

describe("typing", () => {
  it("sends a link with Enter, and a text with Ctrl+Enter", async () => {
    show();
    api.POST.mockReturnValue(new Promise(() => {}));
    fireEvent.change(box(), { target: { value: `${TEXT}\n` } });
    fireEvent.keyDown(box(), { key: "Enter" });
    expect(api.POST).not.toHaveBeenCalled();
    fireEvent.keyDown(box(), { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(api.POST).toHaveBeenCalledOnce());
    press("Stop");
    await waitFor(() => expect(box().disabled).toBe(false));
    fireEvent.change(box(), { target: { value: LINK } });
    fireEvent.keyDown(box(), { key: "Enter" });
    await waitFor(() => expect(api.POST).toHaveBeenCalledTimes(2));
  });

  it("leaves a paste in the middle of a text alone", () => {
    show();
    fireEvent.change(box(), { target: { value: "Backend Developer" } });
    box().setSelectionRange(3, 3);
    expect(paste("something").defaultPrevented).toBe(false);
    expect(api.POST).not.toHaveBeenCalled();
  });
});

describe("what comes along", () => {
  it("is looked at by itself, and leaves the address", async () => {
    answers({ ad: AD, url: LINK });
    history.replaceState(null, "", `/jobs/add?url=${encodeURIComponent(LINK)}&to=board`);
    show(location.search);
    await found();
    expect(asked()).toEqual([["/jobs/look", { text: LINK, html: null }]]);
    expect(location.search).toBe("?to=board");
  });

  it("waits when another site sent it", async () => {
    show(`url=${encodeURIComponent(LINK)}&ask=1`);
    await waitFor(() => expect(box().value).toBe(LINK));
    expect(api.POST).not.toHaveBeenCalled();
  });

  it("can be a page from the bookmark button", async () => {
    answers({ ad: AD, url: LINK });
    history.replaceState(null, "", `/jobs/add#from=${encodeURIComponent(LINK)}&page=${encodeURIComponent("<p>An ad</p>")}`);
    show();
    await found();
    expect(asked()).toEqual([["/jobs/look/page", { url: LINK, html: "<p>An ad</p>" }]]);
    expect(location.hash).toBe("");
  });

  it("says so when a phone couldn't hand it over", async () => {
    show("lost=1");
    expect((await screen.findByRole("alert")).textContent).toMatch(/^What you shared didn't arrive/);
    answers({ why: "too_short", said: "That's too short for a job ad." });
    paste("Too short");
    await waitFor(() => expect(screen.getByRole("alert").textContent).toBe("That's too short for a job ad."));
  });
});

describe("in the demo", () => {
  it("has an example for people without an ad", async () => {
    demo.on = true;
    show();
    answers({ ad: AD });
    press("Use an example");
    await found();
    expect(asked()[0][1].text).toMatch(/^Cloud Engineer\nSuopursu Systems\nOulu, Finland/);
  });
});

it("shows how to get the button for the bookmarks bar", async () => {
  show();
  const ways = within(screen.getByRole("region", { name: "What you can add" }));
  const button = ways.getByRole("button", { name: "Add to Landswell" });
  expect(button.getAttribute("href")).toMatch(/^javascript:void/);
  expect(fireEvent.click(button)).toBe(false);
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.assign(navigator, { clipboard: { writeText } });
  await act(async () => fireEvent.click(ways.getByRole("button", { name: "copy its address" })));
  expect(writeText).toHaveBeenCalledExactlyOnceWith(button.getAttribute("href"));
  expect(ways.getByText(/^Copied\./)).toBeTruthy();
});
