import { describe, expect, it } from "vitest";

import { countLabel } from "./best-matches";

const none = { strong: 0, strong_left: 0, possible: 0, new_strong: 0, new_days: 3, long_open: 0 };
const some = { ...none, strong: 5, strong_left: 2, possible: 30 };

describe("the line above the best matches", () => {
  it("counts the strong ones, and says which are new", () => {
    expect(countLabel(some)).toBe("5 strong matches so far.");
    expect(countLabel({ ...some, new_strong: 2 })).toBe("5 strong matches, 2 of them found in the last 3 days.");
    expect(countLabel({ ...some, new_strong: 5 })).toBe("5 strong matches, found in the last 3 days.");
    expect(countLabel({ ...some, long_open: 1 })).toBe(
      "5 strong matches so far. The one that has been open for over a year comes last.",
    );
    // The others are among today's picks.
    expect(countLabel({ ...some, long_open: 1 }, false)).toBe("5 strong matches so far.");
  });

  it("says when the strong ones have run out", () => {
    expect(countLabel({ ...some, strong_left: 0, new_strong: 5 })).toBe(
      "You've been through all 5 strong matches. These come next.",
    );
    expect(countLabel({ ...some, strong: 1, strong_left: 0 })).toBe(
      "You've been through the one strong match. These come next.",
    );
  });

  it("falls back to the possible ones", () => {
    expect(countLabel({ ...none, possible: 1 })).toBe("One possible match so far.");
    expect(countLabel({ ...none, possible: 12 })).toBe("12 possible matches so far.");
  });
});
