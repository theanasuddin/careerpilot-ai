import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { GoalBox } from "./goal-box";

const agent = { runs_left: 3, runs_a_day: 10 };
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
