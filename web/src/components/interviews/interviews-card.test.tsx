import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail } from "@/lib/api/client";
import { anApplication, anInterview } from "@/lib/interviews.fixture";

import { InterviewsCard, InvitedCard } from "./interviews-card";

vi.mock("@/lib/api/client", () => ({ getApi: () => ({}) }));

const show = (more: Partial<ApplicationDetail>) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <InterviewsCard application={anApplication(more)} />
      <InvitedCard application={anApplication(more)} />
    </QueryClientProvider>,
  );
const titles = () => screen.queryAllByRole("heading", { level: 2 }).map((each) => each.textContent);

afterEach(cleanup);

describe("interviews on an application", () => {
  it("aren't there before anyone has applied, and are asked for while someone waits", () => {
    show({ stage: "saved" });
    expect(titles()).toEqual([]);
    cleanup();
    show({ stage: "applied" });
    expect(titles()).toEqual(["Invited to an interview?"]);
    cleanup();
    show({ stage: "interview" });
    expect(titles()).toEqual(["Interviews"]);
    expect(screen.getByRole("button", { name: "Add an interview" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Get ready for Kaarnavene Labs" }).getAttribute("href")).toBe(
      "/applications/a1/interview",
    );
  });

  it("have the way there, and what's over stands below", () => {
    show({
      interviews: [
        anInterview({ id: "i0", name: "First call", on: "2026-12-10", over: true }),
        anInterview({ kind: "on_site", place: "Kauppakatu 1, Tampere" }),
      ],
    });
    expect(screen.getByRole("link", { name: /^Show it on a map/ }).getAttribute("href")).toContain("Kauppakatu");
    expect(within(screen.getByRole("list", { name: "Over" })).getByText(/^First call, /)).toBeTruthy();
    expect(screen.getByText("At their place, Kauppakatu 1, Tampere")).toBeTruthy();
  });

  it("keep the preparation once they're all over", () => {
    show({ stage: "closed", interviews: [anInterview({ over: true })] });
    expect(screen.getByRole("link", { name: "Your preparation" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Add/ })).toBeNull();
  });
});
