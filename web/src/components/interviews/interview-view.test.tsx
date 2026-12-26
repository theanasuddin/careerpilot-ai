import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, Preparation } from "@/lib/api/client";
import { applicationKey, preparationKey, profileKey } from "@/lib/api/keys";
import { anApplication, anInterview, aPreparation, aQuestion, aTry } from "@/lib/interviews.fixture";
import { saveFile } from "@/lib/save-file";

import { InterviewView } from "./interview-view";

const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
vi.mock("@/lib/save-file", () => ({ saveFile: vi.fn() }));

const answer = (data: unknown, status = 200) =>
  Promise.resolve(status < 300 ? { data, response: { ok: true, status } } : { error: data, response: { ok: false, status } });
const failed = { error: { code: "models_busy", message: "The free models are all busy." } };
/** What the API has when it's asked again. */
let prepared: Preparation;

/** The page as it is after a load. The application is loaded again after each change. */
function show(preparation: Partial<Preparation> = {}, more: Partial<ApplicationDetail> = {}) {
  const application = anApplication({ interviews: [anInterview()], ...more });
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
  queryClient.setQueryData(applicationKey("a1"), application);
  queryClient.setQueryData(preparationKey("a1"), aPreparation(preparation));
  queryClient.setQueryData(profileKey, { full_name: "Mira Lind", phone: null });
  api.GET.mockImplementation((path) => answer(path.endsWith("/preparation") ? prepared : application));
  return render(
    <QueryClientProvider client={queryClient}>
      <InterviewView applicationId="a1" />
    </QueryClientProvider>,
  );
}
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const headings = () => screen.getAllByRole("heading", { level: 2 }).map((each) => each.textContent);
const open = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name, expanded: false }));
/** What a change to a question answers. */
const changes = (more: Parameters<typeof aQuestion>[1]) =>
  api.PATCH.mockImplementation((_, { body }) => answer(aQuestion("q1", { ...more, ...body })));

beforeEach(() => {
  vi.resetAllMocks();
  vi.useFakeTimers({ now: new Date(2026, 11, 28, 10, 0), toFake: ["Date"] });
  prepared = aPreparation();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("getting ready", () => {
  it("begins by itself, once, for someone who has an interview", async () => {
    api.POST.mockReturnValue(answer(aPreparation({ status: "writing" }), 202));
    show({ status: "none", questions: [], for_them: [] });
    await screen.findByText("Reading the ad and your profile. It takes a few seconds.");
    expect(api.POST.mock.calls).toEqual([
      ["/applications/{application_id}/preparation", { params: { path: { application_id: "a1" } } }],
    ]);
  });

  it("waits for a press when nobody has been invited yet", async () => {
    show({ status: "none", questions: [], for_them: [] }, { stage: "applied", interviews: [] });
    expect(api.POST).not.toHaveBeenCalled();
    api.POST.mockReturnValue(answer(aPreparation({ status: "writing" }), 202));
    press("Find the likely questions");
    await waitFor(() => expect(api.POST).toHaveBeenCalledOnce());
  });

  it("goes along with a preparation that's on its way already", async () => {
    api.POST.mockReturnValue(answer({ error: { code: "still_writing", message: "Not yet." } }, 409));
    prepared = aPreparation({ questions: [aQuestion("q9", { question: "Why us?" })] });
    show({ status: "none", questions: [], for_them: [] });
    await screen.findByText("Why us?");
    expect(screen.queryByText("Not yet.")).toBeNull();
  });

  it("says why the questions are plain, and tries again", async () => {
    show({ problem: "models_busy", retry_at: "2026-12-28T23:00:00Z", made_by: null });
    const note = screen.getByText(/^The free models are all busy, so these are the plain questions\. At /);
    expect(note).toBeTruthy();
    api.POST.mockReturnValue(answer(aPreparation({ status: "writing" }), 202));
    press("Try again");
    await waitFor(() => expect(api.POST).toHaveBeenCalledOnce());
  });

  it("puts the look back on top once the last interview is over", () => {
    show({}, { interviews: [anInterview({ on: "2026-12-27", over: true })] });
    expect(headings()).toEqual([
      "How did it go?",
      "Likely questions",
      "What to ask them",
      "When is it?",
      "What to get across",
    ]);
    cleanup();
    show({}, { interviews: [anInterview({ id: "i0", on: "2026-12-10", over: true }), anInterview()] });
    expect(headings()[0]).toBe("Technical interview");
    expect(headings()).toContain("How did it go?");
  });
});

describe("a question", () => {
  const why = { text: "You will run the nightly jobs for payments and fix them when they fail", where: "The work" };
  const outline = [
    { kind: "profile", label: "What you've done", text: "Moved the nightly jobs to Airflow", where: "Kuura Retail" },
    { kind: "you", label: "Only you know", text: "What was hard about it?", where: null },
  ] as Preparation["questions"][number]["outline"];
  const one = (more: Parameters<typeof aQuestion>[1] = {}) => show({ questions: [aQuestion("q1", { why, outline, ...more })] });

  it("opens with what helps, and saves the notes while they're written", async () => {
    vi.useFakeTimers({ now: new Date(2026, 11, 28, 10, 0), toFake: ["Date", "setTimeout", "clearTimeout"] });
    one({ then_ask: "What broke first?" });
    changes({ why, outline });
    open(/^Question q1/);
    expect(screen.getByText("Moved the nightly jobs to Airflow")).toBeTruthy();
    expect(screen.getByText(/What broke first\?/)).toBeTruthy();
    const notes = screen.getByLabelText<HTMLTextAreaElement>(/^Your notes/);
    fireEvent.change(notes, { target: { value: "The night the" } });
    act(() => void vi.advanceTimersByTime(500));
    fireEvent.change(notes, { target: { value: "The night the reports were late" } });
    expect(api.PATCH).not.toHaveBeenCalled();
    act(() => void vi.advanceTimersByTime(1_000));
    vi.useRealTimers();
    await screen.findByText("Saved");
    expect(api.PATCH.mock.calls.map(([, { body }]) => body)).toEqual([{ notes: "The night the reports were late" }]);
  });

  it("puts an example into the notes", async () => {
    one({ notes: "Start with the late report." });
    changes({ why, outline });
    open(/^Question q1/);
    const said = { text: "I moved the jobs to Airflow.", asks: null, doubts: [], made_by: "qwen3.8-27b on Groq" };
    api.POST.mockReturnValue(answer(said));
    press("One way to say it");
    press(await screen.findByRole("button", { name: "Put it in my notes" }).then(() => "Put it in my notes"));
    await waitFor(() => expect(api.PATCH).toHaveBeenCalledOnce());
    expect(api.PATCH.mock.calls[0]![1].body).toEqual({
      notes: "Start with the late report.\n\nI moved the jobs to Airflow.",
    });
    expect(screen.queryByRole("heading", { name: "One way to say it" })).toBeNull();
  });

  it("is ready at once, and isn't when saving it failed", async () => {
    one();
    open(/^Question q1/);
    api.PATCH.mockReturnValueOnce(new Promise((resolve) => setTimeout(() => resolve(answer(failed, 503)), 20)));
    press("I'm ready for this one");
    await screen.findByRole("button", { name: "Ready for this one" });
    expect(screen.getByText("1 of 1 ready")).toBeTruthy();
    await screen.findByRole("button", { name: "I'm ready for this one" });
    expect(screen.queryByText("1 of 1 ready")).toBeNull();
  });

  it("says why it's likely, unless it does so itself", () => {
    one();
    expect(screen.getByText(/You will run the nightly jobs/)).toBeTruthy();
    cleanup();
    one({ question: "Here you'd run the nightly jobs for payments and fix them when they fail. What comes closest?" });
    expect(screen.queryByText(/You will run the nightly jobs/)).toBeNull();
  });

  it("shows how far they are with it", () => {
    show({
      questions: [
        aQuestion("q1", { ready: true, tries: [aTry("t1")] }),
        aQuestion("q2", { tries: [aTry("t2"), aTry("t3")] }),
        aQuestion("q3", { asked: true }),
      ],
    });
    const rows = within(screen.getByRole("region", { name: "The work" })).getAllByRole("listitem");
    expect(rows.map((row) => /(Asked|Ready|Practised twice)$/.exec(row.textContent)?.[0])).toEqual([
      "Ready",
      "Practised twice",
      "Asked",
    ]);
  });

  it("adds one that they expect themselves", async () => {
    one();
    api.POST.mockReturnValue(answer(aQuestion("mine", { topic: "own", why: null, question: "Why did you leave?" }), 201));
    fireEvent.change(screen.getByLabelText("Add one you expect"), { target: { value: " Why did you leave? " } });
    fireEvent.submit(screen.getByLabelText("Add one you expect"));
    await screen.findByRole("region", { name: "Your own" });
    expect(api.POST.mock.calls[0]![1].body).toEqual({ question: "Why did you leave?", for_them: false, asked: false });
    expect(screen.getByLabelText<HTMLInputElement>("Add one you expect").value).toBe("");
  });
});

describe("what to get across", () => {
  it("can be put in one's own words, and back into ours", async () => {
    show();
    press("Change what to get across");
    fireEvent.change(screen.getByLabelText("Point 1"), { target: { value: "I keep things running" } });
    press("One more");
    const mine = aPreparation({ points: [{ text: "I keep things running", where: null }], own_points: true });
    api.PATCH.mockReturnValueOnce(answer(mine));
    press("Save");
    fireEvent.click(await screen.findByRole("button", { name: "Change what to get across" }));
    api.PATCH.mockReturnValueOnce(answer(aPreparation()));
    press("Back to ours");
    await screen.findByText("Moved 40 pipelines to Airflow");
    // An empty point isn't one.
    expect(api.PATCH.mock.calls.map(([, { body }]) => body.points)).toEqual([["I keep things running"], null]);
  });
});

describe("what to take along", () => {
  const job = { title: "Data Engineer", company: { name: "Kaarnavene Labs" }, countries: ["FI"] } as unknown as ApplicationDetail["job"];
  const inPerson = { interviews: [anInterview({ kind: "on_site", place: "Satamakatu 4, Tampere" })], job };

  it("is a list with a link to each document, and one file to print", async () => {
    const papers = [
      { id: "p1", label: "Work certificate, Tuulikello", pages: 1 },
      { id: "p2", label: "Degree certificate, MSc", pages: 2 },
    ];
    show({ take_along: papers }, inPerson);
    const card = within(screen.getByRole("region", { name: "What to take along" }));
    expect(card.getAllByRole("listitem").map((each) => each.textContent)).toEqual([
      "Work certificate, Tuulikello1 page",
      "Degree certificate, MSc2 pages",
    ]);
    expect(card.getByRole("link", { name: /^Degree/ }).getAttribute("href")).toBe("/documents/attachments/p2");
    // The advice is about Finland, and so is its source.
    expect(card.getByRole("link", { name: "Job Market Finland says so (opens in a new tab)" })).toBeTruthy();

    api.GET.mockReturnValueOnce(
      Promise.resolve({
        data: new Blob(["pdf"]),
        response: new Response(null, {
          headers: { "content-disposition": "attachment; filename*=UTF-8''Interview-Papers-Kaarnavene-Labs.pdf" },
        }),
      }),
    );
    press("All of it to print (PDF)");
    await waitFor(() => expect(saveFile).toHaveBeenCalledWith(expect.any(Blob), "Interview-Papers-Kaarnavene-Labs.pdf"));
    expect(api.GET.mock.lastCall?.[0]).toBe("/applications/{application_id}/preparation/papers");
  });

  it("says where to add documents, and leaves Finland out of it elsewhere", () => {
    show({ take_along: [] }, { ...inPerson, job: { ...job, countries: ["SE"] } });
    const card = within(screen.getByRole("region", { name: "What to take along" }));
    expect(card.getByRole("link", { name: "Add them to your documents" }).getAttribute("href")).toBe("/documents#attachments");
    expect(card.queryByRole("link", { name: /Job Market Finland/ })).toBeNull();
  });

  it("is left out when they meet on a screen", () => {
    show();
    expect(screen.queryByRole("region", { name: "What to take along" })).toBeNull();
  });
});

describe("looking back", () => {
  const over = { interviews: [anInterview({ on: "2026-12-27", over: true })] };

  it("writes down what they asked", async () => {
    show({ questions: [aQuestion("q1", { asked: true }), aQuestion("q2")] }, over);
    const list = () => within(screen.getByRole("list", { name: "What they asked" })).getAllByRole("listitem");
    expect(list().map((each) => each.textContent)).toEqual(["Question q1"]);
    api.POST.mockReturnValue(answer(aQuestion("new", { topic: "own", question: "Do you like ferries?", asked: true }), 201));
    fireEvent.change(screen.getByLabelText("They asked"), { target: { value: "Do you like ferries?" } });
    fireEvent.submit(screen.getByLabelText("They asked"));
    await waitFor(() => expect(list()).toHaveLength(2));
    expect(api.POST.mock.calls[0]![1].body).toEqual({ question: "Do you like ferries?", for_them: false, asked: true });
  });

  it("drafts a thank-you, and plans to look for an answer", async () => {
    show({}, over);
    press("Write a thank-you");
    fireEvent.change(await screen.findByLabelText(/^Something you talked about/), { target: { value: "ferries" } });
    const message = screen.getByLabelText<HTMLTextAreaElement>(/^Message/);
    expect(message.value).toContain("Hello Petra,\n\nThank you for your time yesterday. I enjoyed talking about ferries.");
    api.PATCH.mockReturnValue(answer(anApplication(over)));
    api.POST.mockReturnValue(answer(anApplication(over)));
    press("I've sent it");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(api.PATCH.mock.calls[0]![1].body).toEqual({ next: { text: "See if they've answered", on: "2027-01-04" } });
    expect(api.POST.mock.calls[0]![1].body).toEqual({ text: "Thanked them for the interview." });
  });
});
