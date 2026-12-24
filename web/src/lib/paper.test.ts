import { describe, expect, it } from "vitest";

import { bareLink, contactLine } from "./paper";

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
      "Tampere, Finland",
      "+358 40 123 4567",
      "mira@example.com",
      "github.com/mira",
      "mira.example/cv?x=1",
    ]);
  });

  it("leaves out what isn't on the profile", () => {
    expect(contactLine(nothing)).toEqual([]);
    expect(contactLine({ ...nothing, country: "Finland" })).toEqual(["Finland"]);
  });

  it("writes links the way people do", () => {
    expect(bareLink("http://mira.example")).toBe("mira.example");
  });
});
