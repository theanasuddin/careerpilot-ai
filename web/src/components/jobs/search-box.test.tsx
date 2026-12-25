import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { SearchBox } from "./search-box";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const onCommit = vi.fn();
const box = () => screen.getByRole<HTMLInputElement>("searchbox", { name: "Search jobs" });
const type = (value: string) => {
  fireEvent.change(box(), { target: { value } });
  act(() => void vi.advanceTimersByTime(400));
};

beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

it("searches a moment after the last letter", () => {
  render(<SearchBox value="" onCommit={onCommit} />);
  type("node.js ");
  expect(onCommit).toHaveBeenCalledExactlyOnceWith("node.js");
  expect(screen.queryByRole("link")).toBeNull();
  type(`${"a".repeat(300)}`);
  expect(onCommit).toHaveBeenLastCalledWith("a".repeat(200));
});

it("offers to add the job at an address, and doesn't search for it", () => {
  render(<SearchBox value="python" onCommit={onCommit} />);
  type(" https://www.kaarnavene.example/careers/1?a=b ");
  const there = `/jobs/add?url=${encodeURIComponent("https://www.kaarnavene.example/careers/1?a=b")}`;
  expect(screen.getByRole("link", { name: "Add the job on kaarnavene.example" }).getAttribute("href")).toBe(there);
  fireEvent.keyDown(box(), { key: "Enter" });
  expect(push).toHaveBeenCalledExactlyOnceWith(there);
  expect(onCommit).not.toHaveBeenCalled();
});

it("follows the address bar", () => {
  const { rerender } = render(<SearchBox value="python" onCommit={onCommit} />);
  rerender(<SearchBox value="go" onCommit={onCommit} />);
  expect(box().value).toBe("go");
  fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
  expect([box().value, onCommit.mock.lastCall]).toEqual(["", [""]]);
});
