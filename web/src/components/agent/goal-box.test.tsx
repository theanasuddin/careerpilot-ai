import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { takeCarried } from "@/lib/arrivals";

import { GoalBox } from "./goal-box";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
const agent = { runs_left: 3, runs_a_day: 10 };
vi.mock("@/lib/api/models", () => ({ useModelChoices: () => ({}) }));
vi.mock("@/lib/api/agent", () => ({ useAgent: () => ({ data: agent }) }));

beforeEach(() => void (agent.runs_left = 3));
afterEach(cleanup);

function show(onSend: (goal: string) => Promise<boolean>, pending = false) {
  render(
    <GoalBox label="Goal" placeholder="Find" button="Start" pending={pending} error={null} onSend={onSend} />,
  );
  return screen.getByLabelText<HTMLTextAreaElement>("Goal");
}

const press = (box: HTMLElement, options: object = {}) => act(async () => void fireEvent.keyDown(box, { key: "Enter", ...options }));

describe("GoalBox", () => {
  it("sends the goal with Enter and is empty again after", async () => {
    const send = vi.fn(async () => true);
    const box = show(send);
    fireEvent.change(box, { target: { value: "  Find data jobs " } });
    await press(box);
    expect(send).toHaveBeenCalledExactlyOnceWith("Find data jobs");
    expect(box.value).toBe("");
  });

  it("keeps the text when the agent couldn't take it", async () => {
    const box = show(async () => false);
    fireEvent.change(box, { target: { value: "Find data jobs" } });
    await press(box);
    expect(box.value).toBe("Find data jobs");
  });

  it("leaves Enter alone for a new line and for a word that's being composed", async () => {
    const send = vi.fn(async () => true);
    const box = show(send);
    fireEvent.change(box, { target: { value: "データの仕事" } });
    await press(box, { shiftKey: true });
    await press(box, { isComposing: true });
    expect(send).not.toHaveBeenCalled();
  });

  it("doesn't send too little, or twice", async () => {
    const send = vi.fn(async () => true);
    const box = show(send);
    fireEvent.change(box, { target: { value: " a " } });
    await press(box);
    cleanup();
    const busy = show(send, true);
    fireEvent.change(busy, { target: { value: "Find data jobs" } });
    await press(busy);
    expect(send).not.toHaveBeenCalled();
    expect(screen.getByRole<HTMLButtonElement>("button").disabled).toBe(true);
  });

  it("offers to make a job of an ad that's too long for it", () => {
    const box = show(async () => true);
    const paste = (text: string) =>
      fireEvent.paste(box, { clipboardData: { getData: (type: string) => (type === "text/plain" ? text : "<p>An ad</p>") } });
    fireEvent.change(box, { target: { value: "Does this fit me? " } });
    expect(paste("https://jobs.kaarnavene.example/ad/1")).toBe(true);
    expect(screen.queryByRole("status")).toBeNull();

    const ad = "We build software for harbours. ".repeat(40);
    // Nothing of it goes in, or its end would be missing without anyone noticing.
    expect(paste(ad)).toBe(false);
    expect(screen.getByRole("status").textContent).toContain("too long for a question");
    fireEvent.click(screen.getByRole("button", { name: "Add it as a job" }));
    expect(push).toHaveBeenCalledExactlyOnceWith("/jobs/add");
    expect(takeCarried()).toEqual({ draft: ad, given: { kind: "text", text: ad, html: "<p>An ad</p>" } });
    expect(takeCarried()).toBeNull();
    expect([box.value, screen.queryByRole("status")]).toEqual(["Does this fit me? ", null]);
  });

  it("forgets about the ad once they type on", () => {
    const box = show(async () => true);
    fireEvent.paste(box, { clipboardData: { getData: () => "a".repeat(1_001) } });
    expect(screen.getByRole("status")).toBeTruthy();
    fireEvent.change(box, { target: { value: "Find data jobs" } });
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("says when there are new questions, once today's are used up", async () => {
    agent.runs_left = 0;
    const send = vi.fn(async () => true);
    const box = show(send);
    fireEvent.change(box, { target: { value: "Find data jobs" } });
    await press(box);
    expect(send).not.toHaveBeenCalled();
    expect(screen.getByText(/used today's 10 questions\. You get 10 more at \d\d:\d\d\./)).toBeTruthy();
  });
});
