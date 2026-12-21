import { describe, expect, it } from "vitest";

import { safeNextPath } from "./redirect";

describe("safeNextPath", () => {
  it("keeps paths on this site, with their query and hash", () => {
    expect(safeNextPath("/jobs?sort=new#top")).toBe("/jobs?sort=new#top");
  });

  it.each([
    ["missing", null],
    ["empty", ""],
    ["another site", "https://evil.example/today"],
    ["protocol-relative", "//evil.example"],
    ["backslash trick", "/\\evil.example"],
    ["tab trick", "/\t/evil.example"],
    ["relative", "jobs"],
    ["sign-in loop", "/sign-in?next=/today"],
    ["auth route", "/auth/confirm"],
  ])("falls back for %s", (_, value) => {
    expect(safeNextPath(value)).toBe("/today");
  });
});
