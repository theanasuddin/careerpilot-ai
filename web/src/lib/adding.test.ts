import { describe, expect, it } from "vitest";

import {
  addJobHref,
  factsSchema,
  filesProblem,
  isAddress,
  isPicture,
  isSavedLink,
  linkIn,
  MOST_FILES,
  NO_CONTACT,
  pageAt,
  siteOf,
  textOfAd,
  toFacts,
  toJobFacts,
  type Facts,
} from "./adding";

const LINK = "https://jobs.kaarnavene.example/ad/1?from=mail";

describe("links in what someone gives us", () => {
  // The same cases as in the API's test_links_in_what_people_paste.
  it.each([
    [LINK, LINK],
    ["  jobs.example.fi/ad/1 \n", "jobs.example.fi/ad/1"],
    ["www.example.fi", "www.example.fi"],
    ["Backend Developer\nhttps://example.fi/ad/1", "https://example.fi/ad/1"],
    ["Look at this: https://example.fi/ad/1.", "https://example.fi/ad/1"],
    ["Two jobs: https://example.fi/1 https://example.fi/2", null],
    ["neea@example.fi", null],
    ["Backend developer in Tampere", null],
    [`${"We build software for harbours. ".repeat(10)} Apply at https://example.fi/ad/1`, null],
  ])("%j", (said, link) => expect(linkIn(said)).toBe(link));

  it("knows an address from words to search for", () => {
    expect(["https://example.fi/ad/1", "www.example.fi/ad", " http://example.fi "].every(isAddress)).toBe(true);
    expect(["Node.js", "ASP.NET", "example.fi", "https://", "a link: https://example.fi"].some(isAddress)).toBe(false);
  });

  it("names the site", () => {
    expect(siteOf("https://www.kaarnavene.example/careers/1?a=b")).toBe("kaarnavene.example");
    expect(siteOf("jobs.kaarnavene.example/1")).toBe("jobs.kaarnavene.example");
    expect(siteOf("http://")).toBe("http://");
    expect(pageAt(LINK)).toBe(LINK);
    expect(pageAt(" HTTP://kaarnavene.example ")).toBe("http://kaarnavene.example");
    expect(pageAt("kaarnavene.example/1")).toBe("https://kaarnavene.example/1");
    // Nothing that a browser would run
    expect(pageAt("javascript:alert(1)")).toBe("https://javascript:alert(1)");
  });

  it("leads to the page for adding a job", () => {
    expect(addJobHref()).toBe("/jobs/add");
    expect(addJobHref({ link: LINK, toBoard: true })).toBe(`/jobs/add?url=${encodeURIComponent(LINK)}&to=board`);
  });
});

it("gives an ad back as text", () => {
  const ad = `<p>We build software<br>for harbours.</p><h3>What you'll do</h3><ul><li>Design services</li><li>Run
    them</li></ul><p>Tampere</p><table><tr><td>Pay</td><td>5,000</td></tr></table>`;
  expect(textOfAd(ad)).toBe(
    "We build software\nfor harbours.\n\nWhat you'll do\n\n- Design services\n- Run\nthem\n\nTampere\n\nPay 5,000",
  );
  expect(textOfAd("<p>5 &lt; 6 &amp; 7</p><script>steal()</script>")).toContain("5 < 6 & 7");
});

describe("files", () => {
  const file = (name: string, size = 1000, type = "") => ({ name, size, type });

  it("are pictures by their type, or else by their name", () => {
    expect([file("a", 1, "image/heic"), file("IMG_1.HEIC"), file("ad.png")].every(isPicture)).toBe(true);
    expect([file("ad.pdf"), file("ad.png", 1, "text/html")].some(isPicture)).toBe(false);
    expect(isSavedLink(file("Backend developer.webloc")) && isSavedLink(file("ad.URL"))).toBe(true);
  });

  it.each([
    [[file("ad.pdf")], null],
    [[file("1.png"), file("2.png", 9_000_000)], null],
    [[file("ad.pdf", 0)], "This file is empty."],
    [[file("ad.pdf", 5_000_000)], "This file is over 4 MB. Copy the ad's text and paste it."],
    [[file("ad.pdf"), file("1.png")], "Add one file at a time. Only pictures can come together."],
    [Array.from({ length: MOST_FILES + 1 }, () => file("1.png")), "Up to 12 pictures at a time."],
  ])("%#", (files, problem) => expect(filesProblem(files)).toBe(problem));
});

describe("the facts about a job", () => {
  const known = {
    title: "Backend Developer",
    company: null,
    location: "Tampere",
    work_mode: "hybrid",
    employment_type: null,
    closes_on: "2027-01-17",
    salary: null,
    contacts: [{ name: "Neea Turunen", role: null, email: null, phone: "+358 40 123 4567" }],
  } as const;
  const facts = toFacts({ ...known, contacts: [...known.contacts] }, LINK);
  const check = (changes: Partial<Facts>) => {
    const result = factsSchema.safeParse({ ...facts, company: "Kaarnavene Labs", ...changes });
    return result.success ? null : result.error.issues[0].message;
  };

  it("go into the form and out of it again", () => {
    expect(facts).toMatchObject({ company: "", employment_type: "", url: LINK });
    expect(toJobFacts({ ...facts, contacts: [...facts.contacts, NO_CONTACT] })).toEqual({ ...known, company: "", url: LINK });
  });

  it("say what's missing or can't be right", () => {
    expect(check({})).toBeNull();
    expect(check({ company: " " })).toBe("Add the employer.");
    expect(check({ title: "" })).toBe("Add the job title.");
    expect(check({ contacts: [{ ...NO_CONTACT, email: "neea@" }] })).toBe("Write it like name@example.com.");
    expect(check({ contacts: [{ ...NO_CONTACT, email: "neea@kaarnavene.example" }] })).toBeNull();
    expect(check({ url: "not an address" })).not.toBeNull();
  });
});
