import { describe, expect, it } from "vitest";

import { boundsOf, type Shape } from "./ink";
import { onSheet, trace, type Picture } from "./trace";

type Place = (x: number, y: number) => boolean;
/** How light a dot is, from 0 to 1. */
type Light = (x: number, y: number) => number;

/** A picture of 400 by 200 dots, with ink in some places. */
function picture(ink: Place, paper: Light = () => 0.95): Picture {
  const [width, height] = [400, 200];
  const data = new Uint8ClampedArray(width * height * 4).fill(255);
  for (let dot = 0; dot < width * height; dot += 1) {
    const [x, y] = [dot % width, Math.floor(dot / width)];
    const light = paper(x, y) * (ink(x, y) ? 0.15 : 1);
    // The grain of the paper, the same every time.
    data.fill(255 * (light + 0.01 * Math.sin(dot * 12.9)), dot * 4, dot * 4 + 3);
  }
  return { width, height, data };
}

const ring: Place = (x, y) => Math.abs(Math.hypot(x - 120, y - 100) - 40) < 3;
const wave: Place = (x, y) => x > 180 && x < 330 && Math.abs(y - 100 - 25 * Math.sin(x / 12)) < 5;
const signature: Place = (x, y) => ring(x, y) || wave(x, y);
/** More than zero for ink, less for a hole in it. */
const areaOf = (shape: Shape) =>
  shape.reduce((sum, [x, y], at) => sum + x * shape[(at + 1) % shape.length]![1] - shape[(at + 1) % shape.length]![0] * y, 0) / 2;

describe("trace", () => {
  it("finds the ink where it is, and the holes in it", () => {
    const shapes = trace(picture(signature))!;
    const areas = shapes.map(areaOf).sort((a, b) => a - b);
    expect(areas).toHaveLength(3);
    // The inside of the ring runs the other way round, so it stays empty.
    expect(areas[0]! / (-Math.PI * 37 ** 2)).toBeCloseTo(1, 1);
    expect(areas[2]! / (Math.PI * 43 ** 2)).toBeCloseTo(1, 1);
    const { left, right } = boundsOf(shapes);
    expect(Math.abs(left - 78)).toBeLessThan(2);
    expect(Math.abs(right - 330)).toBeLessThan(2);
  });

  it("doesn't mind a dark corner, or a table beside the paper", () => {
    const shaded = trace(picture(signature, (x, y) => 0.9 - x / 800 - y / 800))!;
    const beside = trace(picture(signature, (x) => (x > 375 ? 0.2 : 0.9)))!;
    for (const shapes of [shaded, beside]) {
      expect(shapes).toHaveLength(3);
      expect(Math.abs(boundsOf(shapes).right - 330)).toBeLessThan(2);
    }
  });

  it("keeps what touches the edge when that's the signature", () => {
    const close = trace(picture((x, y) => Math.abs(y - 100 - 97 * Math.sin(x / 30)) < 6))!;
    expect(boundsOf(close).left).toBeLessThan(2);
    expect(boundsOf(close).right).toBeGreaterThan(399);
  });

  it("finds nothing where there's no signature", () => {
    const spot: Place = (x, y) => Math.hypot(x - 200, y - 100) < 6;
    for (const ink of [() => false, () => true, spot]) expect(trace(picture(ink))).toBeNull();
    // A page of text has far too many parts.
    expect(trace(picture((x, y) => y % 12 < 5 && x % 14 < 9))).toBeNull();
  });
});

it("puts it in the middle of the sheet, no larger than people sign", () => {
  const { left, right, top, bottom } = boundsOf(onSheet(trace(picture(signature))!));
  expect(right - left).toBeCloseTo(373);
  expect(bottom - top).toBeLessThan(130.1);
  expect((left + right) / 2).toBeCloseTo(280);
  expect((top + bottom) / 2).toBeCloseTo(140);
});
