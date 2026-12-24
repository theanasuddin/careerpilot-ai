import { describe, expect, it } from "vitest";

import { boundsOf, inkOf, pathOf, pressureOf, shapeOf, type PenPoint, type Shape } from "./ink";

/** A stroke straight to the right, 200 units long. */
const stroke = (pressure = 0.5): PenPoint[] => Array.from({ length: 41 }, (_, at) => [100 + at * 5, 50, pressure]);
const heightOf = (shape: Shape) => boundsOf([shape]).bottom - boundsOf([shape]).top;

describe("shapeOf", () => {
  it("goes round a stroke, as wide as the pen", () => {
    const shape = shapeOf(stroke());
    const { left, right } = boundsOf([shape]);
    expect(right - left).toBeGreaterThan(200);
    expect(right - left).toBeLessThan(206);
    expect(heightOf(shape)).toBeCloseTo(4.4, 0);
    expect(heightOf(shapeOf(stroke(1)))).toBeGreaterThan(heightOf(shape));
  });

  it("makes a dot of a stroke with one point", () => {
    const { left, right, top, bottom } = boundsOf([shapeOf([[100, 50, 0.5]])]);
    expect(right - left).toBeGreaterThan(3);
    expect(bottom - top).toBeGreaterThan(3);
  });
});

describe("pressureOf", () => {
  it("presses less the faster it goes, but not at once", () => {
    const soon = pressureOf(3, 0.5, 8);
    const later = pressureOf(3, 0.5, 800);
    expect(soon).toBeLessThan(0.5);
    expect(later).toBeLessThan(soon);
    expect(later).toBeCloseTo(0.25);
    expect(pressureOf(0, 0.5, 800)).toBeCloseTo(1);
  });
});

describe("inkOf", () => {
  const square: Shape = [[100, 50], [240, 50], [240, 120], [100, 120]];

  it("leaves out the empty paper, and counts in the API's steps", () => {
    expect(inkOf([square])).toEqual({ width: 1000, height: 500, shapes: [[0, 0, 1000, 0, 1000, 500, 0, 500]] });
  });

  it("leaves out points that nobody would miss", () => {
    const more = square.flatMap(([x, y], at): Shape => {
      const [nextX, nextY] = square[(at + 1) % 4]!;
      return Array.from({ length: 50 }, (_, step) => [x + ((nextX - x) * step) / 50, y + ((nextY - y) * step) / 50]);
    });
    expect(more).toHaveLength(200);
    expect(inkOf([more])).toEqual(inkOf([square]));
  });

  it("fits what the API takes, however much they draw", () => {
    const wave = (row: number): PenPoint[] =>
      Array.from({ length: 300 }, (_, at) => [at * 1.8, 20 + row * 5 + 14 * Math.sin(at / 2), 0.5]);
    const ink = inkOf(Array.from({ length: 40 }, (_, row) => shapeOf(wave(row))));
    expect(ink.shapes).toHaveLength(40);
    expect(ink.shapes.flat().length).toBeLessThanOrEqual(12_000);
  });
});

it("writes one path for all the shapes", () => {
  expect(pathOf([[[1, 2], [3.14159, 4], [5, 6]], [7, 8, 9, 10, 11, 12]])).toBe("M1 2 3.14 4 5 6ZM7 8 9 10 11 12Z");
});
