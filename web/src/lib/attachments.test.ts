import { describe, expect, it } from "vitest";

import { CODE } from "./attachments.fixture";
import { boxBetween, isDate, isUnder, joined, moved, sizeLabel, sortedOut } from "./attachments";

const file = (name: string, type: string, size = 9) => {
  const made = new File(["x"], name, { type });
  Object.defineProperty(made, "size", { value: size });
  return made;
};
const pdf = file("todistus.PDF", "");
const photo = file("page.jpg", "image/jpeg");

describe("files that someone chose", () => {
  it("are PDFs and photos", () => {
    expect(sortedOut([photo, pdf])).toEqual({ pdfs: [pdf], photos: [photo] });
  });

  it("say what's wrong with one of them", () => {
    expect(sortedOut([pdf, file("Diploma.docx", "")])).toMatch(/^Diploma\.docx is a Word file\. Save it as a PDF/);
    expect(sortedOut([file("song.mp3", "audio/mpeg")])).toBe("song.mp3 is neither a PDF nor a photo.");
    expect(sortedOut([file("scan.pdf", "application/pdf", 0)])).toBe("scan.pdf is empty.");
    expect(sortedOut([file("thesis.pdf", "application/pdf", 21_000_000)])).toMatch(/^thesis\.pdf is over 20 MB/);
    // A photo is made smaller before it's sent, however large it is.
    expect(sortedOut([file("page.png", "image/png", 30_000_000)])).toBeTypeOf("object");
  });
});

describe("words about a document", () => {
  it("say how large it is", () => {
    expect(sizeLabel({ pages: 1, size_bytes: 62_000 })).toBe("1 page, 62 KB");
    expect(sizeLabel({ pages: 3, size_bytes: 2_500_000 })).toBe("3 pages, 2.5 MB");
  });

  it("know a date when there's enough of it", () => {
    expect(["2026", "2026-06", "2026-06-02"].every(isDate)).toBe(true);
    expect(["", "20", "2026-13", "-06"].some(isDate)).toBe(false);
  });

  it("list several things", () => {
    expect([[], ["a"], ["a", "b"], ["a", "b", "c"]].map(joined)).toEqual(["", "a", "a and b", "a, b and c"]);
  });
});

describe("black bars", () => {
  it("lie between two corners, whichever comes first, and stay on the page", () => {
    const box = boxBetween(2, { x: 0.6, y: 0.5 }, { x: 0.2, y: -0.1 });
    expect(box).toEqual({ page: 2, left: 0.2, top: 0, right: 0.6, bottom: 0.5, kind: null });
    expect(boxBetween(0, { x: 0.5, y: 0.5 }, { x: 0.501, y: 0.5 })).toBeNull();
  });

  it("move with the arrows and stop at the edge", () => {
    const at = { ...CODE, left: 0.005, right: 0.205 };
    const left = moved(at, "ArrowLeft", false)!;
    expect([left.left, left.right]).toEqual([0, expect.closeTo(0.2)]);
    expect(moved(at, "ArrowDown", false)!.top).toBeCloseTo(0.11);
    expect(moved(at, "a", false)).toBeNull();
  });

  it("change their size with Shift, and never to nothing", () => {
    const wider = moved(CODE, "ArrowRight", true)!;
    expect([wider.left, wider.right]).toEqual([CODE.left, expect.closeTo(0.41)]);
    const flat = Array.from({ length: 5 }).reduce<typeof CODE>((bar) => moved(bar, "ArrowUp", true)!, CODE);
    expect(flat.bottom).toBeCloseTo(CODE.top + 0.01);
  });

  it("cover a place when nearly all of it is under one", () => {
    expect(isUnder(CODE, [{ ...CODE, left: CODE.left + 0.002 }])).toBe(true);
    expect(isUnder(CODE, [{ ...CODE, left: CODE.left + 0.05 }])).toBe(false);
    expect(isUnder(CODE, [{ ...CODE, page: 1 }])).toBe(false);
  });
});
