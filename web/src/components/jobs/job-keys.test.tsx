import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { useJobKeys } from "./job-keys";

const saved = vi.fn();
const atTheEnd = vi.fn();

function List({ on = true }: { on?: boolean }) {
  const list = useRef<HTMLUListElement>(null);
  const [jobs, setJobs] = useState(["First", "Second", "Third"]);
  useJobKeys(list, on, atTheEnd);
  return (
    <>
      <input aria-label="Search" />
      <ul ref={list}>
        {jobs.map((job) => (
          <li key={job} data-job>
            <a href={`#${job}`} data-key="enter">
              {job}
            </a>
            <button data-key="s" onClick={() => saved(job)} />
            <button data-key="x" onClick={() => setJobs(jobs.filter((other) => other !== job))} />
          </li>
        ))}
      </ul>
    </>
  );
}

const press = (key: string, options = {}) => fireEvent.keyDown(document.activeElement!, { key, ...options });
const here = () => document.activeElement?.textContent;

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
  vi.clearAllMocks();
});
afterEach(cleanup);

it("goes through the jobs and asks for more at the end", () => {
  render(<List />);
  const seen = ["j", "j", "k", "k", "j", "j", "j"].map((key) => (press(key), here()));
  expect(seen).toEqual(["First", "Second", "First", "First", "Second", "Third", "Third"]);
  expect(atTheEnd).toHaveBeenCalledOnce();
});

it("saves the job someone is at, and none when they aren't at one", () => {
  render(<List />);
  press("s");
  expect(saved).not.toHaveBeenCalled();
  press("j");
  press("J");
  press("s");
  expect(saved.mock.calls).toEqual([["Second"]]);
});

it("goes on to the next job when one is turned down", () => {
  render(<List />);
  press("j");
  press("x");
  expect(screen.queryByText("First")).toBeNull();
  expect(here()).toBe("Second");
  press("j");
  press("x");
  expect(here()).toBe("Second");
});

it("stays out of the way of typing, other shortcuts and people who turned it off", () => {
  const { rerender } = render(<List />);
  press("j", { ctrlKey: true });
  screen.getByLabelText("Search").focus();
  press("j");
  expect(here()).toBe("");
  screen.getByLabelText("Search").blur();
  rerender(<List on={false} />);
  press("j");
  expect(document.activeElement).toBe(document.body);
});
