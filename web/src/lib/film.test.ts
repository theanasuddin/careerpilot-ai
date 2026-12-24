import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { clock, filmLines } from "./film";

describe("filmLines", () => {
  it("reads the words and their seconds", () => {
    const subtitles = "WEBVTT\n\n00:00:02.800 --> 00:00:10.333\nThis is Mira.\n\n00:01:06.500 --> 00:01:11.750\nIt drafts the letter.\n";
    expect(filmLines(subtitles)).toEqual([
      { from: 2.8, to: 10.333, text: "This is Mira." },
      { from: 66.5, to: 71.75, text: "It drafts the letter." },
    ]);
  });

  it("finds a line for every moment of the film between its title and its last card", () => {
    const lines = filmLines(readFileSync("public/film/careerpilot.vtt", "utf8"));
    expect(lines.length).toBeGreaterThan(10);
    for (const [index, line] of lines.slice(1).entries()) expect(line.from).toBe(lines[index].to);
  });
});

it("writes seconds as minutes", () => {
  expect([2.8, 59.99, 66.433, 100].map(clock)).toEqual(["0:02", "0:59", "1:06", "1:40"]);
});
