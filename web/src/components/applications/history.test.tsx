import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, ApplicationEvent } from "@/lib/api/client";

import { HistoryCard } from "./history";

const add = vi.fn();
const edit = vi.fn();
const remove = vi.fn();
const idle = { isPending: false, error: null, reset: () => {} };
vi.mock("@/lib/api/applications", () => ({
  useAddNote: () => ({ mutate: add, ...idle }),
  useEditNote: () => ({ mutate: edit, ...idle }),
  useDeleteNote: () => ({ mutate: remove, ...idle }),
}));

beforeEach(() => void [add, edit, remove].forEach((each) => each.mockReset()));
afterEach(cleanup);

const event = (id: number, more: Partial<ApplicationEvent>): ApplicationEvent => ({
  id, kind: "stage", stage: null, outcome: null, text: null, by_agent: false,
  at: "2026-12-20T10:00:00Z", edited_at: null, ...more,
});

function show() {
  const events = [
    event(3, { kind: "note", text: "Laura leads the team." }),
    event(2, { stage: "applied" }),
    event(1, { stage: "saved", by_agent: true }),
  ];
  const application = { id: "a", reason: "You know Python well.", events } as unknown as ApplicationDetail;
  render(<HistoryCard application={application} />);
}

describe("HistoryCard", () => {
  it("lists what happened, and why the agent picked the job", () => {
    show();
    const [note, applied, saved] = screen.getAllByRole("listitem");
    expect(within(note!).getByText("Laura leads the team.")).toBeTruthy();
    expect(within(applied!).queryByText(/You know Python well/)).toBeNull();
    expect(within(saved!).getByText("Saved by the agent")).toBeTruthy();
    expect(within(saved!).getByText("“You know Python well.”")).toBeTruthy();
  });

  it("adds a note with Ctrl and Enter, and keeps empty ones out", () => {
    show();
    const box = screen.getByLabelText<HTMLTextAreaElement>("New note");
    fireEvent.change(box, { target: { value: "   " } });
    fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
    expect(add).not.toHaveBeenCalled();
    fireEvent.change(box, { target: { value: "Call back on Monday\n" } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(add).not.toHaveBeenCalled();
    fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
    expect(add).toHaveBeenCalledExactlyOnceWith("Call back on Monday", expect.anything());
  });

  it("changes a note", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "Change this note" }));
    const box = screen.getByLabelText<HTMLTextAreaElement>("Note");
    expect(box.value).toBe("Laura leads the team.");
    fireEvent.change(box, { target: { value: "Laura Virtanen leads the team." } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(edit).toHaveBeenCalledExactlyOnceWith("Laura Virtanen leads the team.", expect.anything());
  });

  it("asks before it deletes a note", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "Delete this note" }));
    expect(remove).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(remove).toHaveBeenCalledOnce();
  });
});
