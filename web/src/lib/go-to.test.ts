import { afterEach, describe, expect, it, vi } from "vitest";

import { goTo } from "./go-to";

const LINES = Array.from({ length: 20 }, (_, number) => `Line ${number}.`).join("\n");

function field(value: string): HTMLTextAreaElement {
  const made = document.createElement("textarea");
  made.value = value;
  document.body.append(made);
  return made;
}

afterEach(() => {
  document.body.replaceChildren();
  vi.restoreAllMocks();
});

describe("goTo", () => {
  it("selects a word and scrolls a long text to it", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: false }));
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    vi.spyOn(Element.prototype, "scrollHeight", "get").mockImplementation(function (this: Element) {
      return 20 * (this as HTMLTextAreaElement).value.split("\n").length;
    });
    vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(100);
    const text = field(LINES);

    goTo(text, { word: "Line 15" });

    expect(document.activeElement).toBe(text);
    expect(text.value.slice(text.selectionStart, text.selectionEnd)).toBe("Line 15");
    // Its line is the 16th, and it stands in the middle.
    expect(text.scrollTop).toBe(16 * 20 - 50);
    expect(scrolled).toHaveBeenCalledWith({ block: "center", behavior: "smooth" });
    expect(document.querySelectorAll("textarea")).toHaveLength(1);
  });

  it("leaves the cursor alone when the word isn't there any more", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    Element.prototype.scrollIntoView = vi.fn();
    const text = field("All of it is right.");
    text.setSelectionRange(3, 3);
    goTo(text, { word: "recieved" });
    expect([text.selectionStart, text.selectionEnd]).toEqual([3, 3]);
  });
});
