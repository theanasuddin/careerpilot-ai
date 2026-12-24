import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { LanguageRows, rowProblems, type LanguageRow } from "@/components/profile/language-rows";

import { useFirstProblem } from "./use-first-problem";

const scrolled = vi.fn();
beforeEach(() => {
  Element.prototype.scrollIntoView = scrolled;
});
afterEach(() => {
  cleanup();
  scrolled.mockClear();
});

function Form({ start }: { start: LanguageRow[] }) {
  const form = useRef<HTMLDivElement>(null);
  const goToProblem = useFirstProblem(form);
  const [rows, setRows] = useState(start);
  const [checked, setChecked] = useState(false);
  return (
    <div ref={form}>
      <LanguageRows rows={rows} onChange={setRows} problems={checked ? rowProblems(rows) : {}} unsure={["fr"]} />
      <button
        onClick={() => {
          setChecked(true);
          goToProblem();
        }}
      >
        Save
      </button>
    </div>
  );
}

test("goes to the first thing that needs fixing, as often as someone asks", () => {
  render(<Form start={[{ code: "en", level: "c1" }, { code: "fr", level: "" }, { code: "de", level: "" }]} />);
  // Before anyone presses the button, only the one from the CV has a note.
  expect(screen.getAllByText("Your CV doesn't say how well you speak it.")).toHaveLength(1);
  const save = screen.getByRole("button", { name: "Save" });
  const french = screen.getByRole("combobox", { name: "Your level in French" });

  fireEvent.click(save);
  expect(document.activeElement).toBe(french);
  expect(screen.queryByText(/^Your CV doesn't say/)).toBeNull();
  save.focus();
  fireEvent.click(save);
  expect(document.activeElement).toBe(french);

  fireEvent.change(french, { target: { value: "b1" } });
  fireEvent.click(save);
  expect(document.activeElement).toBe(screen.getByRole("combobox", { name: "Your level in German" }));
  expect(scrolled).toHaveBeenCalledTimes(3);
});
