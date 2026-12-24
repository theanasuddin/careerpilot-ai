import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { Film } from "./film";

const LINES = [
  { from: 2.8, to: 10.3, text: "This is Mira." },
  { from: 10.3, to: 15.4, text: "She gives the agent a goal." },
];

let lessMotion = false;
const play = vi.fn(() => Promise.resolve());
const pause = vi.fn();

beforeEach(() => {
  lessMotion = false;
  vi.stubGlobal("matchMedia", () => ({ matches: lessMotion }));
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(play);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(pause);
  Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  play.mockClear();
  pause.mockClear();
});

const film = () => screen.getByLabelText<HTMLVideoElement>(/^The film/);

it("starts by itself, muted, and stops when you leave", () => {
  const { unmount } = render(<Film lines={LINES} />);
  expect(play).toHaveBeenCalledOnce();
  expect(film().muted).toBe(true);
  expect(pause).not.toHaveBeenCalled();
  unmount();
  expect(pause).toHaveBeenCalledOnce();
});

it("waits for someone who wants less motion", () => {
  lessMotion = true;
  render(<Film lines={LINES} />);
  expect(play).not.toHaveBeenCalled();
});

it("goes to the line you press and marks the one that's on", () => {
  render(<Film lines={LINES} />);
  const [first, second] = screen.getAllByRole("button");
  expect(second.textContent).toBe("0:10She gives the agent a goal.");
  fireEvent.click(second);
  expect(film().currentTime).toBe(10.3);
  fireEvent.timeUpdate(film());
  expect(second.getAttribute("aria-current")).toBe("true");
  expect(first.getAttribute("aria-current")).toBeNull();
});
