import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Application } from "@/lib/api/client";

import { Board } from "./board";

vi.mock("@/lib/api/applications", () => ({
  useRemoveApplication: () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null }),
}));

const onMove = vi.fn();
beforeEach(() => void onMove.mockClear());
afterEach(cleanup);

function application(id: string, title: string, stage: Application["stage"], more: Partial<Application> = {}): Application {
  const job = {
    id: 1,
    title,
    company: { id: 1, slug: "acme", name: "Acme", website: null },
    cities: ["Tampere"],
    countries: ["FI"],
    location_scope: "europe",
    location_text: null,
    work_mode: "hybrid",
    closed_at: null,
    closes_on: null,
    match: { score: 82, strength: "strong" },
  } as unknown as Application["job"];
  return {
    id, job, stage, outcome: null, reason: null, started: true, applied_on: null, next: null, interview: null, letter: null, cv: null, answers: 0,
    moved_at: "2026-12-20T10:00:00Z", created_at: "2026-12-20T10:00:00Z", ...more,
  };
}

const engineer = application("a", "Data Engineer", "saved");
const developer = application("b", "Python Developer", "applied", { applied_on: "2020-03-04" });

const column = (name: string) => screen.getByRole("region", { name });
const card = (title: string) => screen.getByRole("link", { name: title }).closest("li")!;
const dataTransfer = { setData: () => {}, effectAllowed: "", dropEffect: "" };

async function pickUp(title: string) {
  fireEvent.dragStart(card(title), { dataTransfer });
  // The ways to close it show up a moment later.
  await screen.findByText("Drop it here to close it");
}

describe("Board", () => {
  it("has a column for each stage with its cards", () => {
    render(<Board applications={[engineer, developer]} shown="saved" onMove={onMove} />);
    expect(within(column("Saved")).getByRole("link").getAttribute("href")).toBe("/applications/a");
    expect(within(column("Applied")).getByText("Applied on 4 Mar 2020")).toBeTruthy();
    expect(within(column("Offer")).getByText("For when they want you.")).toBeTruthy();
  });

  it("says on saved jobs until when someone can apply", () => {
    const ending = (id: string, title: string, stage: Application["stage"]) => {
      const known = application(id, title, stage);
      return { ...known, job: { ...known.job, closes_on: "2020-03-04" } };
    };
    render(
      <Board
        applications={[ending("c", "Data Analyst", "saved"), ending("d", "Tester", "applied")]}
        shown="saved"
        onMove={onMove}
      />,
    );
    expect(within(card("Data Analyst")).getByText("Closed on 4 Mar 2020")).toBeTruthy();
    expect(within(card("Tester")).queryByText(/^Closed/)).toBeNull();
  });

  it("moves a card to the column it's dropped on", async () => {
    render(<Board applications={[engineer, developer]} shown="saved" onMove={onMove} />);
    await pickUp("Data Engineer");
    // Where it is already is no place to drop it.
    fireEvent.drop(column("Saved"), { dataTransfer });
    expect(onMove).not.toHaveBeenCalled();
    fireEvent.dragOver(column("Interview"), { dataTransfer });
    fireEvent.drop(column("Interview"), { dataTransfer });
    expect(onMove).toHaveBeenCalledExactlyOnceWith(engineer, "interview", null);
    await waitFor(() => expect(screen.queryByText("Drop it here to close it")).toBeNull());
  });

  it("closes a card that's dropped on an ending", async () => {
    render(<Board applications={[developer]} shown="applied" onMove={onMove} />);
    await pickUp("Python Developer");
    fireEvent.drop(screen.getByText("No answer"), { dataTransfer });
    expect(onMove).toHaveBeenCalledExactlyOnceWith(developer, "closed", "no_answer");
  });

  it("leaves everything as it was when a card is let go elsewhere", async () => {
    render(<Board applications={[engineer]} shown="saved" onMove={onMove} />);
    await pickUp("Data Engineer");
    fireEvent.dragEnd(card("Data Engineer"), { dataTransfer });
    expect(screen.queryByText("Drop it here to close it")).toBeNull();
    expect(onMove).not.toHaveBeenCalled();
  });

  it("moves a card with its menu too", async () => {
    render(<Board applications={[engineer]} shown="saved" onMove={onMove} />);
    const menu = screen.getByRole("button", { name: "Move or remove Data Engineer" });
    fireEvent.keyDown(menu, { key: "Enter" });
    const items = (await screen.findAllByRole("menuitem")).map((item) => item.textContent);
    expect(items).toEqual([
      "Applied", "Interview", "Offer", "Rejected", "No answer", "You withdrew", "You took the job", "Remove",
    ]);
    fireEvent.click(screen.getByRole("menuitem", { name: "Applied" }));
    expect(onMove).toHaveBeenCalledExactlyOnceWith(engineer, "applied", null);
  });
});
