import { describe, expect, it } from "vitest";

import {
  aboutSchema,
  dateRange,
  EMPTY_ITEM,
  formatDate,
  isWebAddress,
  schemaFor,
  splitPoints,
  toAboutValues,
  toItemInput,
  toItemValues,
  toProfileInput,
} from "./profile";

describe("dates on a profile", () => {
  it("shows a month when the CV gives one", () => {
    expect(formatDate("2024-06")).toBe("Jun 2024");
    expect(formatDate("2024")).toBe("2024");
  });

  it("describes a range in words", () => {
    const dates = { start_date: "2024-06", end_date: null, is_current: true };
    expect(dateRange(dates)).toBe("Jun 2024 to now");
    expect(dateRange({ ...dates, is_current: false, end_date: "2025" })).toBe("Jun 2024 to 2025");
    expect(dateRange({ ...dates, is_current: false, end_date: "2024-06" })).toBe("Jun 2024");
    expect(dateRange({ ...dates, is_current: false })).toBe("From Jun 2024");
    expect(dateRange({ start_date: null, end_date: "2023", is_current: false })).toBe("2023");
    expect(dateRange({ start_date: null, end_date: null, is_current: false })).toBe("");
  });
});

describe("a phone number", () => {
  const about = toAboutValues({ full_name: "Mira Lind", links: [] });
  const problem = (phone: string) => aboutSchema.safeParse({ ...about, phone }).error?.issues[0]?.message;

  it("can be written the way people write them, or left out", () => {
    for (const phone of ["", "+358 40 123 4567", "040-1234567", "(03) 555 0100", " 040 123 4567 "]) {
      expect(problem(phone)).toBeUndefined();
    }
    for (const phone of ["forty", "123", "040 123 4567 (work)"]) {
      expect(problem(phone)).toBe("Write it with digits, such as +358 40 123 4567.");
    }
  });

  it("is nothing rather than an empty text", () => {
    expect(toProfileInput(about).phone).toBeNull();
    expect(toProfileInput({ ...about, phone: "040 123 4567" }).phone).toBe("040 123 4567");
  });
});

describe("the form for one entry", () => {
  const values = { ...EMPTY_ITEM, title: "Data Engineer" };
  const messages = (changes: Partial<typeof values>) => {
    const result = schemaFor("experience").safeParse({ ...values, ...changes });
    return result.success ? {} : Object.fromEntries(result.error.issues.map((i) => [i.path[0], i.message]));
  };

  it("takes one point per line, with or without bullets", () => {
    expect(splitPoints("- Built it\n\n\u2022 Ran it \nT-shirt sizes")).toEqual([
      "Built it",
      "Ran it",
      "T-shirt sizes",
    ]);
  });

  it("survives a round trip", () => {
    const item = {
      title: "Data Engineer",
      organization: "Wolt",
      location: null,
      start_date: "2024-06",
      end_date: null,
      is_current: true,
      url: null,
      highlights: ["Built pipelines", "Ran them"],
      on_cv: false,
    };
    // The form doesn't ask about the CV, so it has to be told.
    expect(toItemInput(toItemValues(item), item.on_cv)).toEqual(item);
  });

  it("drops the end date of something that's still going on", () => {
    expect(toItemInput({ ...values, end_date: "2025", is_current: true }).end_date).toBeNull();
  });

  it("checks what the API would refuse", () => {
    expect(messages({})).toEqual({});
    expect(messages({ title: " " })).toEqual({ title: "This can't be empty." });
    expect(messages({ start_date: "24" })).toHaveProperty("start_date");
    expect(messages({ start_date: "-06" })).toHaveProperty("start_date");
    expect(messages({ start_date: "2024", end_date: "2023-12" })).toHaveProperty("end_date");
    expect(messages({ start_date: "2024", end_date: "2024-01" })).toEqual({});
    expect(messages({ url: "javascript:alert(1)" })).toHaveProperty("url");
    expect(messages({ points: Array(26).fill("x").join("\n") })).toHaveProperty("points");
  });

  it("accepts links the way people type them", () => {
    expect(["github.com/me", "https://me.dev", "www.me.fi/cv?x=1"].every(isWebAddress)).toBe(true);
    expect(["me", "mailto:me@x.fi", "http://", "two words.com"].some(isWebAddress)).toBe(false);
  });
});
