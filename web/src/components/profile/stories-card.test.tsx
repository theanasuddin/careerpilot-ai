import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MAX_STORIES, type Story } from "@/lib/stories";

import { StoriesCard } from "./stories-card";

const save = vi.fn<(stories: Story[]) => Promise<void>>();
vi.mock("@/lib/api/stories", () => ({
  useSaveStories: () => ({ mutateAsync: save, reset: vi.fn(), isPending: false, error: null }),
}));

const PATH: Story = { topic: "path", text: "I grew up next to a small harbour." };
const MISTAKE: Story = { topic: "mistake", text: "I released on a Friday." };
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const press = (name: string | RegExp) => fireEvent.click(button(name));
const kept = () => save.mock.lastCall![0];
const ideas = () =>
  within(screen.getByRole("group", { name: "Tell about" })).getAllByRole("button").map((each) => each.textContent);

beforeEach(() => {
  save.mockReset();
  save.mockResolvedValue();
});
afterEach(cleanup);

describe("StoriesCard", () => {
  it("offers a few things to tell about, and keeps what they tell", async () => {
    const { rerender } = render(<StoriesCard stories={[]} />);
    expect(ideas()).toEqual([
      "What you're proud of", "What you like about the work", "How you got into this", "A mistake, and what came of it",
      "A disagreement", "More ideas",
    ]);
    press("How you got into this");
    const field = screen.getByRole("textbox", { name: "How you got into this" });
    expect(document.activeElement).toBe(field);
    expect(screen.getByText(/^A letter may use it when it has to do with the job\./)).toBeTruthy();
    expect((button("Save") as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(field, { target: { value: ` ${PATH.text} ` } });
    press("Save");
    await waitFor(() => expect(kept()).toEqual([PATH]));

    rerender(<StoriesCard stories={[PATH]} />);
    expect(await screen.findByRole("heading", { name: "How you got into this" })).toBeTruthy();
    await waitFor(() => expect(document.activeElement).toBe(button("Edit: How you got into this")));
    // What they've told about comes after everything else.
    press("More ideas");
    expect(ideas().at(-1)).toBe("How you got into this");
  });

  it("says which ones wait until an employer asks", () => {
    render(<StoriesCard stories={[PATH, MISTAKE]} />);
    const [path, mistake] = within(screen.getByRole("list", { name: "What you've told" })).getAllByRole("listitem");
    expect(within(path).queryByText("Only when asked")).toBeNull();
    expect(within(mistake).getByText("Only when asked")).toBeTruthy();
    press("Edit: A mistake, and what came of it");
    expect(screen.getByText(/^It only comes up when an employer asks for it\./)).toBeTruthy();
  });

  it("changes one, and leaves it alone after Cancel", async () => {
    render(<StoriesCard stories={[PATH, MISTAKE]} />);
    press("Edit: How you got into this");
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Something else" } });
    press("Cancel");
    expect(save).not.toHaveBeenCalled();
    await waitFor(() => expect(document.activeElement).toBe(button("Edit: How you got into this")));
    press("Edit: How you got into this");
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "By boat." } });
    press("Save");
    await waitFor(() => expect(kept()).toEqual([{ topic: "path", text: "By boat." }, MISTAKE]));
  });

  it("removes one, and puts it back where it was", async () => {
    const { rerender } = render(<StoriesCard stories={[PATH, MISTAKE]} />);
    press("Remove: How you got into this");
    await waitFor(() => expect(kept()).toEqual([MISTAKE]));
    rerender(<StoriesCard stories={[MISTAKE]} />);
    expect(await screen.findByText("Removed \u201cHow you got into this\u201d.")).toBeTruthy();
    press("Undo");
    await waitFor(() => expect(kept()).toEqual([PATH, MISTAKE]));
  });

  it("keeps what they typed when it couldn't be saved", async () => {
    save.mockRejectedValue(new Error("offline"));
    render(<StoriesCard stories={[]} />);
    press("What you're proud of");
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "I built it." } });
    press("Save");
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(screen.getByRole<HTMLTextAreaElement>("textbox").value).toBe("I built it.");
  });

  it("asks for nothing more when there's no room", () => {
    render(<StoriesCard stories={Array.from({ length: MAX_STORIES }, () => PATH)} />);
    expect(screen.queryByRole("group", { name: "Tell about" })).toBeNull();
  });
});
