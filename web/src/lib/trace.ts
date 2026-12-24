import { boundsOf, SHEET, type Shape } from "@/lib/ink";

/** The dots of a picture, row by row, with red, green, blue and how solid each one is. */
export type Picture = { width: number; height: number; data: Uint8ClampedArray };

/** Something for every dot of a picture, row by row. */
type Dots = { width: number; height: number; at: Float32Array };

/** Where a signature from a picture goes on the sheet, at most. On paper that's 4 cm by 1.4. */
const ROOM = { width: 373, height: 130 };
/** What's this much darker than the paper could be ink. Less is the paper itself, or a shadow. */
const DARK_ENOUGH = 0.18;

/** The ink of a signature on a photo or a scan, where it is there. Null when there's nothing on it
 * that looks like one. */
export function trace(picture: Picture): Shape[] | null {
  const dark = softened(darkness(picture));
  const line = lineBetween(dark);
  return line === null ? null : writing(blotsOf(dark, line), picture);
}

/** In the middle of the sheet, and no larger than people sign. */
export function onSheet(shapes: Shape[]): Shape[] {
  const { left, top, right, bottom } = boundsOf(shapes);
  const scale = Math.min(ROOM.width / (right - left), ROOM.height / (bottom - top));
  return shapes.map((shape) =>
    shape.map(([x, y]) => [
      SHEET.width / 2 + (x - (left + right) / 2) * scale,
      SHEET.height / 2 + (y - (top + bottom) / 2) * scale,
    ]),
  );
}

/** How much darker than the paper around it every dot is, from 0 to 1. */
function darkness({ width, height, data }: Picture): Dots {
  const light = new Float32Array(width * height);
  for (let dot = 0; dot < light.length; dot += 1) {
    const [red, green, blue] = [data[dot * 4]!, data[dot * 4 + 1]!, data[dot * 4 + 2]!];
    light[dot] = (0.3 * red + 0.59 * green + 0.11 * blue) / 255;
  }
  const paper = paperOf({ width, height, at: light });
  const at = light.map((dot, index) => Math.max(0, 1 - dot / paper(index % width, Math.floor(index / width))));
  return { width, height, at };
}

/** How light the paper is at every place. On a photo, one corner is always darker than another. */
function paperOf({ width, height, at }: Dots): (x: number, y: number) => number {
  const size = Math.max(8, Math.ceil(Math.max(width, height) / 40));
  const [across, down] = [Math.ceil(width / size), Math.ceil(height / size)];
  const lightest = new Float32Array(across * down);
  for (let row = 0; row < down; row += 1) {
    for (let column = 0; column < across; column += 1) {
      const seen: number[] = [];
      for (let y = row * size; y < Math.min(height, (row + 1) * size); y += 2) {
        for (let x = column * size; x < Math.min(width, (column + 1) * size); x += 2) seen.push(at[y * width + x]!);
      }
      // Not the very lightest, which could be a reflection.
      lightest[row * across + column] = seen.sort((a, b) => a - b)[Math.floor(seen.length * 0.8)]!;
    }
  }
  // Under a thick line there's hardly any paper to see, but there is right beside it.
  const paper = lightest.map((_, index) => {
    const [column, row] = [index % across, Math.floor(index / across)];
    let most = 0.05;
    for (let y = Math.max(0, row - 1); y <= Math.min(down - 1, row + 1); y += 1) {
      for (let x = Math.max(0, column - 1); x <= Math.min(across - 1, column + 1); x += 1) {
        most = Math.max(most, lightest[y * across + x]!);
      }
    }
    return most;
  });
  const cell = (column: number, row: number) =>
    paper[Math.min(down - 1, Math.max(0, row)) * across + Math.min(across - 1, Math.max(0, column))]!;
  return (x, y) => {
    const [column, row] = [(x + 0.5) / size - 0.5, (y + 0.5) / size - 0.5];
    const [left, top] = [Math.floor(column), Math.floor(row)];
    const [right, below] = [column - left, row - top];
    return (
      (1 - below) * ((1 - right) * cell(left, top) + right * cell(left + 1, top)) +
      below * ((1 - right) * cell(left, top + 1) + right * cell(left + 1, top + 1))
    );
  };
}

/** Every dot with a bit of those around it, so that the grain of the paper goes. There's a border
 * of nothing too, so that every line of ink ends. */
function softened({ width, height, at }: Dots): Dots {
  const [wide, high] = [width + 2, height + 2];
  const across = new Float32Array(wide * high);
  const both = new Float32Array(wide * high);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const here = y * width + x;
      const [before, after] = [x ? at[here - 1]! : 0, x + 1 < width ? at[here + 1]! : 0];
      across[(y + 1) * wide + x + 1] = (before + 2 * at[here]! + after) / 4;
    }
  }
  for (let y = 1; y <= height; y += 1) {
    for (let x = 1; x <= width; x += 1) {
      const here = y * wide + x;
      both[here] = (across[here - wide]! + 2 * across[here]! + across[here + wide]!) / 4;
    }
  }
  return { width: wide, height: high, at: both };
}

/** From how dark on it's ink: halfway between the ink and the paper. */
function lineBetween({ at }: Dots): number | null {
  const often = new Uint32Array(256);
  for (const dark of at) often[Math.min(255, Math.floor(dark * 256))]! += 1;
  // The darkest few dots of all could be dust.
  let [darkest, dust] = [255, at.length / 5000];
  while (darkest > 0 && (dust -= often[darkest]!) > 0) darkest -= 1;
  if (darkest / 256 < DARK_ENOUGH) return null;
  let line = darkest / 512;
  for (let round = 0; round < 8; round += 1) {
    const [lighter, darker] = [mean(often, 0, line), mean(often, line, 1)];
    line = (lighter + darker) / 2;
  }
  return line;
}

function mean(often: Uint32Array, from: number, to: number): number {
  let [sum, count] = [0, 0];
  for (let dark = Math.ceil(from * 256); dark < to * 256; dark += 1) {
    sum += often[dark]! * ((dark + 0.5) / 256);
    count += often[dark]!;
  }
  return count ? sum / count : from;
}

/** Ink that hangs together: what goes round it and round the holes in it, how much there is of it,
 * and how long the way round is. */
type Blot = { shapes: Shape[]; area: number; round: number };

/** The lines along which the ink begins, between the dots ("marching squares"). They go round it
 * the way a stroke of the pen does, and round a hole in it the other way. */
function blotsOf(dark: Dots, line: number): Blot[] {
  const { width, height, at } = dark;
  // Between two dots beside each other the number is even, and between two below each other odd.
  const next = new Map<number, number>();
  for (let y = 0; y + 1 < height; y += 1) {
    for (let x = 0; x + 1 < width; x += 1) {
      const here = y * width + x;
      const corners =
        (at[here]! >= line ? 1 : 0) +
        (at[here + 1]! >= line ? 2 : 0) +
        (at[here + width + 1]! >= line ? 4 : 0) +
        (at[here + width]! >= line ? 8 : 0);
      if (corners === 0 || corners === 15) continue;
      const sides = { top: here * 2, right: here * 2 + 3, below: (here + width) * 2, left: here * 2 + 1 };
      for (const [from, to] of WAYS[corners]!) next.set(sides[from], sides[to]);
    }
  }
  const first = firstOf(dark, line);
  const blots = new Map<number, Blot>();
  for (const start of next.keys()) {
    const shape: Shape = [];
    let ink = start >> 1;
    for (let side: number | undefined = start; side !== undefined; ) {
      const here = side >> 1;
      const other = side % 2 ? here + width : here + 1;
      const along = (line - at[here]!) / (at[other]! - at[here]!);
      const [x, y] = [here % width, Math.floor(here / width)];
      shape.push(side % 2 ? [x, y + along] : [x + along, y]);
      ink = at[here]! >= line ? here : other;
      const after: number | undefined = next.get(side);
      next.delete(side);
      side = after;
    }
    const blot = blots.get(first(ink)) ?? { shapes: [], area: 0, round: 0 };
    blots.set(first(ink), {
      shapes: [...blot.shapes, shape.slice(0, -1)],
      area: blot.area + areaOf(shape),
      round: blot.round + lengthOf(shape),
    });
  }
  return [...blots.values()];
}

/** Tells the first of all the dots that hang together with one, so it's the same for all of them. */
function firstOf({ width, at }: Dots, line: number): (dot: number) => number {
  const before = Int32Array.from(at, (_, dot) => dot);
  const first = (dot: number) => {
    while (before[dot] !== dot) dot = before[dot] = before[before[dot]!]!;
    return dot;
  };
  for (let dot = width; dot < at.length; dot += 1) {
    if (at[dot]! < line) continue;
    for (const beside of [dot - 1, dot - width]) {
      if (at[beside]! < line) continue;
      const [one, other] = [first(dot), first(beside)];
      before[Math.max(one, other)] = Math.min(one, other);
    }
  }
  return first;
}

type Side = "top" | "right" | "below" | "left";
/** For the corners of four dots that are ink (1 top left, 2 top right, 4 below right, 8 below
 * left): where the line comes in and where it goes out. */
const WAYS: Record<number, [Side, Side][]> = {
  1: [["top", "left"]],
  2: [["right", "top"]],
  3: [["right", "left"]],
  4: [["below", "right"]],
  5: [["top", "left"], ["below", "right"]],
  6: [["below", "top"]],
  7: [["below", "left"]],
  8: [["left", "below"]],
  9: [["top", "below"]],
  10: [["right", "top"], ["left", "below"]],
  11: [["right", "below"]],
  12: [["left", "right"]],
  13: [["top", "right"]],
  14: [["left", "top"]],
};

/** Without specks, and without the edge of the paper or a shadow at the side. Null when what's left
 * isn't handwriting. */
function writing(blots: Blot[], picture: Picture): Shape[] | null {
  const thin = blots.filter((blot) => widthOf([blot]) < Math.max(picture.width, picture.height) * 0.05);
  const pen = widthOf(thin);
  const lines = thin.filter(({ area }) => area > pen * pen * 0.5);
  const inside = lines.filter((blot) => !sidesOf(blot, picture).length);
  // When the picture ends right at the signature, nearly all of it is at the side.
  const kept = isLong(inside) ? lines.filter((blot) => belongs(blot, widthOf(inside), picture)) : lines;
  // More than so many parts, and it's a page of text, or no paper at all.
  if (!isLong(kept) || kept.length > 80) return null;
  // Pale spots in the ink aren't holes.
  return kept.flatMap(({ shapes }) => shapes.filter((shape) => Math.abs(areaOf(shape)) > pen * pen * 0.1));
}

/** Handwriting has lines that are much longer than the pen is wide. Specks and stains don't. */
function isLong(blots: Blot[]): boolean {
  return blots.some(({ round }) => round / 2 > 12 * widthOf(blots));
}

/** Whether something at the side could be a part of the signature. The edge of the paper is wider
 * than the pen, or runs right through the picture. */
function belongs(blot: Blot, pen: number, picture: Picture): boolean {
  const sides = sidesOf(blot, picture).join(" ");
  return !sides || (!/left.*right|top.*bottom/.test(sides) && widthOf([blot]) < pen * 1.6);
}

function sidesOf({ shapes }: Blot, { width, height }: Picture): string[] {
  const { left, top, right, bottom } = boundsOf(shapes);
  const sides = { left: left < 3, right: right > width - 2, top: top < 3, bottom: bottom > height - 2 };
  return Object.entries(sides).flatMap(([side, there]) => (there ? side : []));
}

/** How wide these lines are, on average. */
function widthOf(blots: Blot[]): number {
  return (2 * sum(blots, ({ area }) => area)) / Math.max(1, sum(blots, ({ round }) => round));
}

/** Less than zero when it goes round the other way, as it does round a hole. */
function areaOf(shape: Shape): number {
  return sum(shape, ([x, y], [nextX, nextY]) => x * nextY - nextX * y) / 2;
}

function lengthOf(shape: Shape): number {
  return sum(shape, ([x, y], [nextX, nextY]) => Math.hypot(nextX - x, nextY - y));
}

function sum<T>(all: T[], of: (each: T, next: T) => number): number {
  return all.reduce((before, each, at) => before + of(each, all[(at + 1) % all.length]!), 0);
}
