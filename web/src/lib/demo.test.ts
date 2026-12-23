import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DEMO_SCRIPT } from "./demo";

/** As a page has it that was loaded just now. */
async function load() {
  vi.resetModules();
  return import("./demo");
}

const clear = () => {
  document.cookie = "cp-demo=; path=/; max-age=0";
  delete document.documentElement.dataset.demo;
};
beforeEach(clear);
afterEach(clear);

describe("the demo's cookie", () => {
  it("counts from the next page load on", async () => {
    const page = await load();
    expect(page.demoToken()).toBeNull();
    page.startDemo("demo_abc");
    expect(page.demoToken()).toBeNull();

    const next = await load();
    expect(next.demoToken()).toBe("demo_abc");
    next.endDemo();
    // The page that's open goes on with the copy it was loaded for.
    expect(next.demoToken()).toBe("demo_abc");
    expect((await load()).demoToken()).toBeNull();
  });

  it("isn't mixed up with another one", async () => {
    document.cookie = "not-cp-demo=x; path=/";
    expect((await load()).demoToken()).toBeNull();
    document.cookie = "not-cp-demo=; path=/; max-age=0";
  });

  it("marks the page before the first paint", async () => {
    const mark = () => new Function(DEMO_SCRIPT)();
    mark();
    expect(document.documentElement.dataset.demo).toBeUndefined();
    (await load()).startDemo("demo_abc");
    mark();
    expect(document.documentElement.dataset.demo).toBe("");
  });
});
