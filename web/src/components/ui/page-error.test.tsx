import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { PageError } from "./page-error";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("says so, and passes the error on to whoever listens", () => {
  const reportError = vi.fn();
  vi.stubGlobal("reportError", reportError);
  const error = new TypeError("No 'title'");
  render(<PageError error={error} />).rerender(<PageError error={error} />);

  expect(screen.getByRole("heading").textContent).toBe("Something broke on this page");
  expect(screen.getByRole("button", { name: "Load it again" })).toBeTruthy();
  expect(reportError.mock.calls).toEqual([[error]]);
});
