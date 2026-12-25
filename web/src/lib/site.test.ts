import { describe, expect, it } from "vitest";

import { metadata as demo } from "@/app/demo/page";
import { metadata as film } from "@/app/film/page";
import { metadata as home } from "@/app/page";
import { metadata as privacy } from "@/app/privacy/page";
import sitemap from "@/app/sitemap";

import { PUBLIC_PAGES, SITE } from "./site";

const PAGES = { "/": home, "/demo": demo, "/film": film, "/privacy": privacy };

describe("what search engines get", () => {
  it("lists the pages that anyone may find", () => {
    expect(sitemap().map(({ url }) => url)).toEqual(PUBLIC_PAGES.map((path) => SITE + path));
    expect(Object.keys(PAGES)).toEqual([...PUBLIC_PAGES]);
  });

  it.each(PUBLIC_PAGES)("%s says where it lives and what it's about", (path) => {
    const { title, description, alternates, robots } = PAGES[path];
    expect(alternates?.canonical).toBe(path);
    expect(robots).toMatchObject({ index: true });
    // Longer ones are cut off in the results.
    expect((title as { absolute: string }).absolute.length).toBeLessThanOrEqual(60);
    expect(description?.length).toBeLessThanOrEqual(160);
  });
});
