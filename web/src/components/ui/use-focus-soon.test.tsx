import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { useFocusSoon } from "./use-focus-soon";

/** A form that's gone once it's saved, and a list that the saved thing comes into a moment later. */
function List({ items, version = 1 }: { items: string[]; version?: number }) {
  const [open, setOpen] = useState(true);
  const list = useRef<HTMLDivElement>(null);
  const focusSoon = useFocusSoon(list);
  return (
    <div ref={list}>
      {items.map((item) => (
        <button key={`${item}-${version}`} data-focus={item}>
          {item}
        </button>
      ))}
      {open ? (
        <button
          onClick={() => {
            setOpen(false);
            focusSoon('[data-focus="new"]');
          }}
        >
          Save
        </button>
      ) : null}
      <input aria-label="Search" />
    </div>
  );
}

function save() {
  const button = screen.getByRole("button", { name: "Save" });
  button.focus();
  fireEvent.click(button);
}

afterEach(cleanup);

describe("useFocusSoon", () => {
  it("waits until it's on the page", () => {
    const { rerender } = render(<List items={["old"]} />);
    save();
    expect(document.activeElement).toBe(document.body);
    rerender(<List items={["old", "new"]} />);
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "new" }));
  });

  it("finds it again when something newer takes its place", () => {
    const { rerender } = render(<List items={["new"]} />);
    save();
    const before = screen.getByRole("button", { name: "new" });
    expect(document.activeElement).toBe(before);
    rerender(<List items={["new"]} version={2} />);
    const now = screen.getByRole("button", { name: "new" });
    expect(now).not.toBe(before);
    expect(document.activeElement).toBe(now);
  });

  it("leaves someone alone who's gone on to something else", () => {
    const { rerender } = render(<List items={["old"]} />);
    save();
    screen.getByRole("textbox", { name: "Search" }).focus();
    rerender(<List items={["old", "new"]} />);
    expect(document.activeElement).toBe(screen.getByRole("textbox", { name: "Search" }));
  });
});
