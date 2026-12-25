import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, createEvent, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Interview, Invitation } from "@/lib/api/client";
import { anApplication, anInterview } from "@/lib/interviews.fixture";

import { InterviewDialog } from "./interview-form";

const api = vi.hoisted(() => ({ POST: vi.fn(), PUT: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));

const INVITATION: Invitation = {
  name: "Technical interview",
  kind: "video",
  moments: [{ on: "2026-12-29", at: "13:00", minutes: 60 }],
  place: "https://meet.google.com/abc",
  people: ["Petra Salo, Team Lead"],
  notes: "Please have a code sample ready.",
  remarks: [],
};
const answer = (data: unknown, status = 200) =>
  Promise.resolve(status < 300 ? { data, response: { ok: true, status } } : { error: data, response: { ok: false, status } });
const reads = (more: Partial<Invitation> = {}) => api.POST.mockReturnValueOnce(answer({ ...INVITATION, ...more }));

const done = vi.fn();
function show(interview: Interview | null = null) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <InterviewDialog applicationId="a1" interview={interview} open onOpenChange={done} />
    </QueryClientProvider>,
  );
}
const field = (name: string | RegExp) => screen.getByLabelText<HTMLInputElement>(name);
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const box = () => field(/^The invitation/);
const values = () =>
  [/^What/, /^How/, /^Day/, /^Time/, /^Length/, /^Link/, /^Who/, /^Good to/].map((name) => field(name).value);

function paste(text: string) {
  const event = createEvent.paste(box(), { clipboardData: { getData: (kind: string) => (kind === "text/plain" ? text : "") } });
  fireEvent(box(), event);
}

beforeEach(() => vi.resetAllMocks());
afterEach(cleanup);

describe("adding an interview", () => {
  it("reads an invitation as soon as it's pasted, and saves what the person agrees with", async () => {
    show();
    reads();
    paste("We'd like to meet you on 29 December at 13.");
    await screen.findByText("Filled in below. Look it over before you save it.");
    expect(api.POST).toHaveBeenLastCalledWith("/interviews/read", {
      body: { text: "We'd like to meet you on 29 December at 13." },
    });
    expect(values()).toEqual([
      "Technical interview",
      "video",
      "2026-12-29",
      "13:00",
      "60",
      "https://meet.google.com/abc",
      "Petra Salo, Team Lead",
      "Please have a code sample ready.",
    ]);
    fireEvent.change(field(/^Who/), { target: { value: "Petra Salo, Team Lead\n\n Jari Koski " } });
    api.POST.mockReturnValueOnce(answer(anApplication(), 201));
    press("Add it");
    await waitFor(() => expect(done).toHaveBeenCalledWith(false));
    expect(api.POST).toHaveBeenLastCalledWith("/applications/{application_id}/interviews", {
      params: { path: { application_id: "a1" } },
      body: {
        name: "Technical interview",
        kind: "video",
        on: "2026-12-29",
        at: "13:00",
        minutes: 60,
        place: "https://meet.google.com/abc",
        people: ["Petra Salo, Team Lead", "Jari Koski"],
        notes: "Please have a code sample ready.",
      },
    });
  });

  it("lets them choose when there's more than one time", async () => {
    show();
    const late = { on: "2026-12-30", at: "09:30", minutes: null };
    reads({ moments: [...INVITATION.moments, late], remarks: ["The day after is a holiday in Finland."] });
    paste("Tuesday at 13 or Wednesday at 9:30?");
    const offered = await screen.findByRole("group", { name: "They offer more than one time. Which one is yours?" });
    expect(screen.getByText("The day after is a holiday in Finland.")).toBeTruthy();
    const [first, second] = within(offered).getAllByRole("button");
    expect([first, second].map((each) => each!.getAttribute("aria-pressed"))).toEqual(["true", "false"]);
    fireEvent.click(second!);
    expect([field(/^Day/).value, field(/^Time/).value, field(/^Length/).value]).toEqual(["2026-12-30", "09:30", ""]);
    expect(second!.getAttribute("aria-pressed")).toBe("true");
  });

  it("says so when it found nothing, and keeps what's typed", async () => {
    show();
    fireEvent.change(field(/^What/), { target: { value: "Coffee with Petra" } });
    reads({ name: null, kind: null, moments: [], place: null, people: [], notes: null });
    fireEvent.change(box(), { target: { value: "Looking forward to it!" } });
    press("Read it");
    await screen.findByText("We found no day, place or person in it. Fill in what you know.");
    expect(field(/^What/).value).toBe("Coffee with Petra");
  });

  it("asks for a name and a day, and names an interview with a press", async () => {
    show();
    press("Add it");
    await screen.findByText("Which day is it?");
    press("First call");
    await waitFor(() => expect(screen.queryByText("What is it? First call, for example.")).toBeNull());
    expect(field(/^What/).value).toBe("First call");
    expect(api.POST).not.toHaveBeenCalled();
  });

  it("asks a task when it's due instead of how long it takes", () => {
    show();
    fireEvent.change(field(/^How/), { target: { value: "task" } });
    expect(field(/^To be done by/)).toBeTruthy();
    expect(screen.queryByLabelText(/^Length/)).toBeNull();
  });

  it("shows what the API says at its field", async () => {
    show(anInterview());
    api.PUT.mockReturnValueOnce(
      answer(
        { error: { code: "invalid_input", message: "Check it.", fields: [{ path: "on", message: "That's too long ago." }] } },
        422,
      ),
    );
    press("Save");
    await screen.findByText("That's too long ago.");
    expect(done).not.toHaveBeenCalled();
  });
});

describe("changing an interview", () => {
  it("has what's known in it, and no box for the invitation", async () => {
    show(anInterview());
    expect(screen.queryByLabelText(/^The invitation/)).toBeNull();
    expect(field(/^What/).value).toBe("Technical interview");
    fireEvent.change(field(/^Time/), { target: { value: "14:30" } });
    api.PUT.mockReturnValueOnce(answer(anApplication()));
    press("Save");
    await waitFor(() => expect(done).toHaveBeenCalledWith(false));
    expect(api.PUT.mock.calls[0]![1]).toMatchObject({
      params: { path: { interview_id: "i1" } },
      body: { at: "14:30", on: "2026-12-29", people: ["Petra Salo, Team Lead"] },
    });
  });
});
