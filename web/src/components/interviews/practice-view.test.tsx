import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { InterviewQuestion, Preparation, Try } from "@/lib/api/client";
import { applicationKey, preparationKey } from "@/lib/api/keys";
import { anApplication, aPreparation, aQuestion, aTry } from "@/lib/interviews.fixture";
import { aProfile } from "@/lib/profile.fixture";

import { PracticeView } from "./practice-view";
import type { Recorded } from "./use-recorder";

const { api, push, address, recorder } = vi.hoisted(() => ({
  api: { GET: vi.fn(), PUT: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() },
  push: vi.fn(),
  address: { search: "" },
  recorder: { able: false, done: undefined as ((recorded: Recorded) => void) | undefined },
}));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
  useSearchParams: () => new URLSearchParams(address.search),
}));
// jsdom has no microphone.
vi.mock("./use-recorder", () => ({
  MOST_SECONDS: 180,
  canRecord: () => recorder.able,
  useRecorder: (onDone: (recorded: Recorded) => void) => {
    recorder.done = onDone;
    return { state: "off", seconds: 0, quiet: false, trouble: null, meter: { current: null }, start: vi.fn(), stop: vi.fn(), forget: vi.fn() };
  },
}));

const answer = (data: unknown, status = 200) =>
  Promise.resolve(status < 300 ? { data, response: { ok: true, status } } : { error: data, response: { ok: false, status } });

function show(preparation: Partial<Preparation> = {}, search = "") {
  address.search = search;
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
  queryClient.setQueryData(applicationKey("a1"), anApplication());
  queryClient.setQueryData(preparationKey("a1"), aPreparation(preparation));
  render(
    <QueryClientProvider client={queryClient}>
      <PracticeView applicationId="a1" />
    </QueryClientProvider>,
  );
}
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const asked = () => screen.getByRole("heading", { level: 2 }).textContent;
const looksAtIt = (more: Partial<Try> = {}) => api.POST.mockReturnValueOnce(answer(aTry("new", more), 201));
const feedback = () => screen.findByRole("heading", { name: "Your answer, as they'd hear it" });
const box = () => screen.getByRole<HTMLTextAreaElement>("textbox");
async function handIn(words: string) {
  fireEvent.change(box(), { target: { value: words } });
  press("Get feedback");
  await feedback();
}

beforeEach(() => {
  vi.resetAllMocks();
  recorder.able = false;
  window.scrollTo = vi.fn();
  URL.createObjectURL = () => "blob:answer";
  URL.revokeObjectURL = () => {};
  HTMLMediaElement.prototype.pause = () => {};
});
afterEach(cleanup);

describe("practising", () => {
  it("looks at an answer, and goes on with what they'd ask next", async () => {
    show();
    expect(asked()).toBe("Question q1");
    expect(screen.getByText("1 of 3")).toBeTruthy();
    looksAtIt();
    await handIn(" I moved the nightly jobs to Airflow. ");
    expect(api.POST).toHaveBeenLastCalledWith("/interviews/questions/{question_id}/tries", {
      params: { path: { question_id: "q1" } },
      body: { answer: "I moved the nightly jobs to Airflow.", seconds: null, asked: "Question q1" },
    });
    expect(screen.getByText("Say what changed for the people who use it.")).toBeTruthy();

    press("Answer that one too");
    expect(asked()).toBe("How did you know that it worked?");
    expect(document.activeElement).toBe(screen.getByRole("heading", { level: 2 }));
    looksAtIt({ id: "newer", next_question: null });
    await handIn("The reports were on time.");
    expect(api.POST.mock.calls.at(-1)![1].body.asked).toBe("How did you know that it worked?");
    expect(screen.queryByRole("button", { name: "Answer that one too" })).toBeNull();
    // The one before this one is still there to look at.
    expect(screen.getByRole("button", { name: "Your earlier answer" })).toBeTruthy();
  });

  it("goes from question to question, and shows the round at the end", async () => {
    show();
    looksAtIt();
    await handIn("I moved the nightly jobs to Airflow.");
    press("Next question");
    expect(asked()).toBe("Question q2");
    for (const [at, name] of [["q2", "Next question"], ["q3", "Finish the round"]] as const) {
      looksAtIt({ id: at, asked: `Question ${at}` });
      await handIn("Something else.");
      press(name);
    }
    await screen.findByRole("heading", { name: "That was the round" });
    expect(screen.getAllByRole("listitem").map((each) => each.textContent)).toEqual([
      "Question q1Practised",
      "Question q2Practised",
      "Question q3Practised",
    ]);
    press("Another round");
    expect(asked()).toBe("Question q1");
  });

  it("stays with the one question they chose", async () => {
    show({}, "question=q3");
    expect(asked()).toBe("Question q3");
    expect(screen.queryByText(/ of 3/)).toBeNull();
    looksAtIt();
    await handIn("I asked them why.");
    press("Back to your preparation");
    expect(push).toHaveBeenCalledWith("/applications/a1/interview");
  });

  it("puts an answer below the notes that are there", async () => {
    const question: InterviewQuestion = aQuestion("q1", { notes: "Start with the late report." });
    show({ questions: [question] });
    looksAtIt({ answer: "I moved the jobs." });
    await handIn("I moved the jobs.");
    api.PATCH.mockReturnValue(answer({ ...question, notes: "Start with the late report.\n\nI moved the jobs." }));
    press("Put it in my notes");
    await screen.findByRole("button", { name: "In your notes" });
    expect(api.PATCH.mock.calls[0]![1].body).toEqual({ notes: "Start with the late report.\n\nI moved the jobs." });
  });

  it("deletes an earlier answer", async () => {
    show({ questions: [aQuestion("q1", { tries: [aTry("old"), aTry("newer", { answer: "The second one." })] })] });
    press("Your 2 earlier answers");
    api.DELETE.mockReturnValue(answer(undefined, 204));
    // The newest is on top.
    fireEvent.click(screen.getAllByRole("button", { name: "Delete this answer" })[0]!);
    await screen.findByRole("button", { name: "Your earlier answer" });
    expect(api.DELETE.mock.calls[0]![1].params.path).toEqual({ try_id: "newer" });
    expect(screen.queryByText("The second one.")).toBeNull();
  });

  it("says when there's no more feedback today", () => {
    show({ practice_left: 0 });
    expect(screen.getByText("That's all the feedback for today. Tomorrow there's more.")).toBeTruthy();
    fireEvent.change(box(), { target: { value: "An answer" } });
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Get feedback" }).disabled).toBe(true);
    cleanup();
    show({ practice_left: 1 });
    expect(screen.getByText("We can look at 1 more answer today.")).toBeTruthy();
  });

  it("sends those without questions to their preparation", () => {
    show({ status: "none", questions: [] });
    expect(screen.getByRole("heading", { name: "Nothing to practise yet" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Go to your preparation" })).toBeTruthy();
  });
});

describe("an answer about themselves", () => {
  it("stays on their profile when they want that", async () => {
    show({ questions: [aQuestion("q1", { question: "Tell us about a mistake.", story: "mistake" })] });
    looksAtIt({ asked: "Tell us about a mistake.", answer: "I deleted a table that I took for a copy." });
    await handIn("I deleted a table that I took for a copy.");
    const told = { topic: "proud" as const, text: "I built the page on the wall." };
    api.GET.mockImplementation((path) => answer(path === "/profile" ? aProfile({ stories: [told] }) : aPreparation()));
    api.PUT.mockReturnValue(answer(aProfile()));
    press("Keep it on my profile");
    await screen.findByRole("button", { name: "On your profile" });
    // Behind what they've told already.
    expect(api.PUT.mock.calls).toEqual([
      ["/profile/stories", { body: { stories: [told, { topic: "mistake", text: "I deleted a table that I took for a copy." }] } }],
    ]);
  });

  it("isn't offered for a question about the work", async () => {
    show();
    looksAtIt();
    await handIn("I moved the nightly jobs to Airflow.");
    expect(screen.queryByRole("button", { name: "Keep it on my profile" })).toBeNull();
  });
});

describe("speaking", () => {
  const said = { recording: new Blob(["sound"], { type: "audio/webm" }), seconds: 42 };

  it("writes down what was said, and lets them put it right", async () => {
    recorder.able = true;
    show({ can_hear: true });
    expect(screen.queryByRole("textbox")).toBeNull();
    fireEvent.change(screen.getByLabelText("in"), { target: { value: "fi" } });
    api.POST.mockReturnValueOnce(answer({ text: "I moved the nightly jobs to Air Flow.", seconds: 41 }));
    act(() => recorder.done?.(said));
    await screen.findByText("What we heard. Put right what isn't what you said.");
    const [path, { body, bodySerializer }] = api.POST.mock.calls[0]!;
    expect([path, body.language]).toEqual(["/interviews/questions/{question_id}/heard", "fi"]);
    const form: FormData = bodySerializer();
    expect([form.get("language"), (form.get("recording") as File).size]).toEqual(["fi", 5]);

    fireEvent.change(box(), { target: { value: "I moved the nightly jobs to Airflow." } });
    looksAtIt({ seconds: 41 });
    press("Get feedback");
    await feedback();
    expect(api.POST.mock.calls[1]![1].body).toEqual({
      answer: "I moved the nightly jobs to Airflow.",
      seconds: 41,
      asked: "Question q1",
    });
    press("Answer again");
    expect(screen.getByRole("button", { name: "Start speaking" })).toBeTruthy();
  });

  it("gives way to typing, and stays that way for the next question", async () => {
    recorder.able = true;
    show({ can_hear: true });
    fireEvent.click(screen.getByLabelText("Type it"));
    looksAtIt();
    await handIn("I moved the nightly jobs to Airflow.");
    press("Next question");
    expect(box()).toBeTruthy();
  });

  it("says what went wrong when nobody could hear it", async () => {
    recorder.able = true;
    show({ can_hear: true });
    api.POST.mockReturnValueOnce(answer({ error: { code: "nothing_heard", message: "We didn't hear any words." } }, 422));
    act(() => recorder.done?.(said));
    await screen.findByText("We didn't hear any words.");
    await waitFor(() => expect(screen.getByRole("button", { name: "Start speaking" })).toBeTruthy());
  });

  it("is only offered where someone can hear it", () => {
    recorder.able = true;
    show({ can_hear: false });
    expect(screen.queryByLabelText("Say it")).toBeNull();
    expect(box()).toBeTruthy();
  });
});
