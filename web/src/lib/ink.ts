import { getStroke } from "perfect-freehand";

import type { Ink } from "@/lib/api/client";

export type Point = [x: number, y: number];
/** Where a pen was, and how hard it was pressed, from 0 to 1. */
export type PenPoint = [x: number, y: number, pressure: number];
/** What goes round some ink. What goes round the inside of an "o" runs the other way. */
export type Shape = Point[];

/** The sheet that people sign on. It stands for 6 cm of paper. */
export const SHEET = { width: 560, height: 280 };
/** How many steps the API counts from one side of the sheet to the other, and how many numbers
 * it takes in all. */
const [STEPS, MOST_NUMBERS] = [4000, 12_000];

/** A line of nearly half a millimetre. It's thinner where the pen was fast. */
const PEN = { size: 4.4, thinning: 0.6, smoothing: 0.6, streamline: 0.4, simulatePressure: false, last: true };

/** The ink that a stroke of the pen leaves. */
export function shapeOf(stroke: PenPoint[]): Shape {
  return rounded(getStroke(stroke, PEN) as Shape);
}

/** How hard a pen would have been pressed, for a mouse and a finger, which can't tell. The faster
 * it went, the less, and it takes a moment to change. */
export function pressureOf(speed: number, before: number, passed: number): number {
  return before + (1 / (1 + speed) - before) * (1 - Math.exp(-passed / 40));
}

/** The outline of a stroke has a corner wherever the pen was seen. This goes round them in curves,
 * made of lines so short that nobody sees them. */
function rounded(corners: Shape): Shape {
  return corners.flatMap((corner, at) => {
    const from = between(corners.at(at - 1)!, corner);
    const to = between(corner, corners[(at + 1) % corners.length]!);
    const steps = Math.min(16, Math.max(1, Math.ceil(Math.hypot(to[0] - from[0], to[1] - from[1]))));
    return Array.from({ length: steps }, (_, step): Point => {
      const [there, left] = [step / steps, 1 - step / steps];
      const on = (axis: 0 | 1) =>
        left * left * from[axis] + 2 * left * there * corner[axis] + there * there * to[axis];
      return [on(0), on(1)];
    });
  });
}

function between(a: Point, b: Point): Point {
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
}

/** Everything on the sheet, without the empty paper around it. */
export function inkOf(shapes: Shape[]): Ink {
  const { left, top, right, bottom } = boundsOf(shapes);
  const steps = (length: number) => Math.min(STEPS, Math.round((length * STEPS) / SHEET.width));
  return {
    width: Math.max(1, steps(right - left)),
    height: Math.max(1, steps(bottom - top)),
    shapes: lean(shapes).map((shape) => shape.flatMap(([x, y]) => [steps(x - left), steps(y - top)])),
  };
}

export type Bounds = { left: number; top: number; right: number; bottom: number };

export function boundsOf(shapes: Shape[]): Bounds {
  const bounds = { left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity };
  for (const [x, y] of shapes.flat()) {
    bounds.left = Math.min(bounds.left, x);
    bounds.top = Math.min(bounds.top, y);
    bounds.right = Math.max(bounds.right, x);
    bounds.bottom = Math.max(bounds.bottom, y);
  }
  return bounds;
}

/** With as few points as possible, and few enough for the API. */
function lean(shapes: Shape[]): Shape[] {
  // A hundredth of a millimetre can't be seen. If that isn't enough, it takes twice as much.
  for (let spare = 0.1; ; spare *= 2) {
    const kept = shapes.map((shape) => withoutSpare(shape, spare)).filter((shape) => shape.length > 2);
    if (kept.reduce((sum, shape) => sum + shape.length * 2, 0) <= MOST_NUMBERS) return kept;
  }
}

/** Without the points that are nearly on the way between two others (Ramer, Douglas, Peucker). */
function withoutSpare(shape: Shape, spare: number): Shape {
  // The way back to the first point counts too, so it's two lines: to the middle, and back.
  const middle = Math.floor(shape.length / 2);
  const kept = new Set([0, middle]);
  const parts: [number, number][] = [
    [0, middle],
    [middle, shape.length],
  ];
  for (let part = parts.pop(); part; part = parts.pop()) {
    const [first, last] = part;
    let [furthest, distance] = [first, spare];
    for (let at = first + 1; at < last; at += 1) {
      const away = fromLine(shape[at]!, shape[first]!, shape[last % shape.length]!);
      if (away > distance) [furthest, distance] = [at, away];
    }
    if (furthest === first) continue;
    kept.add(furthest);
    parts.push([first, furthest], [furthest, last]);
  }
  return shape.filter((_, at) => kept.has(at));
}

function fromLine([x, y]: Point, [ax, ay]: Point, [bx, by]: Point): number {
  const [wide, high] = [bx - ax, by - ay];
  const length = wide * wide + high * high;
  const along = length ? Math.min(1, Math.max(0, ((x - ax) * wide + (y - ay) * high) / length)) : 0;
  return Math.hypot(x - ax - along * wide, y - ay - along * high);
}

/** All the ink for the `d` of one SVG path. In a path for each shape, the inside of an "o" would
 * be full. */
export function pathOf(shapes: (Shape | number[])[]): string {
  return shapes.map((shape) => `M${shape.flat().map((at) => Number(at.toFixed(2))).join(" ")}Z`).join("");
}
