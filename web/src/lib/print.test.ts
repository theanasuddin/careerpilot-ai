import { describe, expect, it } from "vitest";

import { bareLink, contactLine, longDate } from "./print";

describe("the top of a letter", () => {
  const nothing = { city: null, country: null, phone: null, email: null, links: [] };

  it("says how to reach someone, in one line", () => {
    const line = contactLine({
      city: "Tampere",
      country: "Finland",
      phone: "+358 40 123 4567",
      email: "mira@example.com",
      links: ["https://www.github.com/mira/", "https://mira.example/cv?x=1"],
    });
    expect(line).toEqual([
      { text: "Tampere, Finland" },
      { text: "+358 40 123 4567" },
      { text: "mira@example.com", href: "mailto:mira@example.com" },
      { text: "github.com/mira", href: "https://www.github.com/mira/" },
      { text: "mira.example/cv?x=1", href: "https://mira.example/cv?x=1" },
    ]);
  });

  it("leaves out what isn't on the profile", () => {
    expect(contactLine(nothing)).toEqual([]);
    expect(contactLine({ ...nothing, country: "Finland" })).toEqual([{ text: "Finland" }]);
  });

  it("writes links and dates the way people do", () => {
    expect(bareLink("http://mira.example")).toBe("mira.example");
    expect(longDate(new Date(2026, 11, 2))).toBe("2 December 2026");
  });
});
