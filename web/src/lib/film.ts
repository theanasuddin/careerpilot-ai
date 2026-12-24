/** What the film says at the bottom of the picture, and from which second to which. */
export interface FilmLine {
  from: number;
  to: number;
  text: string;
}

const CUE = /^([\d:.]+) --> ([\d:.]+)\r?\n(.+)$/gm;

function seconds(time: string): number {
  return time.split(":").reduce((sum, part) => sum * 60 + Number(part), 0);
}

/** The lines in a file of subtitles (WebVTT). */
export function filmLines(subtitles: string): FilmLine[] {
  return [...subtitles.matchAll(CUE)].map(([, from, to, text]) => ({ from: seconds(from), to: seconds(to), text }));
}

/** 66.4 seconds are 1:06. */
export function clock(second: number): string {
  const whole = Math.floor(second);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}
