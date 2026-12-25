import { describe, expect, it } from "vitest";

import { goodSize, MOST_DOTS, MOST_STRIPS, sizesFor, stripsOf, type Size } from "./pictures";

const dots = ({ width }: Size, height: number) => width * height;

describe("pictures of an ad", () => {
  it.each([
    ["a phone's screenshot", { width: 1170, height: 2532 }, 800],
    ["a long one", { width: 1080, height: 14_000 }, 800],
    ["a whole page on a computer", { width: 1280, height: 9000 }, 1280],
    ["a photo", { width: 3024, height: 4032 }, 1440],
    ["a wide screen", { width: 3840, height: 2160 }, 1920],
    ["a small one", { width: 500, height: 300 }, 500],
  ])("get a good size: %s", (_, size, width) => {
    const good = goodSize(size);
    expect(good.width).toBe(width);
    expect(good.height / good.width).toBeCloseTo(size.height / size.width, 2);
  });

  it("are cut into strips that a model sees all of", () => {
    const size = { width: 800, height: 3000 };
    const strips = stripsOf(size);
    expect(strips.length).toBe(4);
    expect(strips[0].top).toBe(0);
    for (const [index, { top, height }] of strips.entries()) {
      expect(dots(size, height)).toBeLessThanOrEqual(MOST_DOTS);
      // A line that's cut in two is whole in the next one.
      if (index) expect(strips[index - 1].top + strips[index - 1].height - top).toBeGreaterThanOrEqual(59);
    }
    const last = strips[strips.length - 1];
    expect(last.top + last.height).toBe(size.height);
    expect(stripsOf({ width: 800, height: 600 })).toEqual([{ top: 0, height: 600 }]);
  });

  it("get smaller until there are few enough strips", () => {
    const long = Array.from({ length: 3 }, () => ({ width: 1280, height: 9000 }));
    const sizes = sizesFor(long);
    expect(sizes.flatMap(stripsOf).length).toBeLessThanOrEqual(MOST_STRIPS);
    expect(sizes[0].width).toBeLessThan(1280);
    // One that fits stays as it is.
    expect(sizesFor([{ width: 1280, height: 1000 }])).toEqual([{ width: 1280, height: 1000 }]);
  });
});
