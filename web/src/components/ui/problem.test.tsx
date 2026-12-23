import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/errors";

import { Problem } from "./problem";

afterEach(cleanup);

const refusal = (code: string, message: string) => {
  const error = new ApiError(403, code, message);
  render(<Problem error={error} />);
};

describe("Problem", () => {
  it("tells what the demo doesn't do without calling it an error", () => {
    refusal("demo", "The demo asks no models.");
    expect(screen.getByRole("status").textContent).toBe("The demo asks no models.");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows everything else as an error, and nothing when all is well", () => {
    refusal("limit", "That was today's last letter.");
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByText("That was today's last letter.")).toBeTruthy();
    cleanup();
    const { container } = render(<Problem error={null} />);
    expect(container.textContent).toBe("");
  });
});
