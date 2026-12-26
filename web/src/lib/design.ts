import type {
  CvPart,
  CvPiece,
  Design,
  DesignChoices,
  DesignPage,
  DesignPreview,
  DesignReading,
  Shorter,
} from "@/lib/api/client";
import { countOf } from "@/lib/agent";

type Option<T extends string> = { value: T; label: string };

/** What the preview can show. */
export type Shown = "cv" | "letter";

export const SHOWN: Option<Shown>[] = [
  { value: "cv", label: "CV" },
  { value: "letter", label: "Cover letter" },
];

export const STYLES: (Option<Design["style"]> & { about: string })[] = [
  { value: "classic", label: "Classic", about: "Your name in the middle, and small capitals over thin lines." },
  { value: "shoreline", label: "Shoreline", about: "The typeface and the fading red lines of Landswell." },
  { value: "plain", label: "Plain", about: "No lines at all, only type and the space around it." },
  { value: "timeline", label: "Timeline", about: "Dates on the left, along a line that runs past all you did." },
  { value: "compact", label: "Compact", about: "Smaller and closer, for a long career on few pages." },
];

export const TYPEFACES: { legend: string; options: Option<Design["typeface"]>[] }[] = [
  {
    legend: "With serifs",
    options: [
      { value: "latin_modern", label: "Latin Modern" },
      { value: "source_serif", label: "Source Serif" },
      { value: "charter", label: "Charter" },
      { value: "garamond", label: "EB Garamond" },
      { value: "libertinus", label: "Libertinus" },
      { value: "pagella", label: "Pagella" },
    ],
  },
  {
    legend: "Without serifs",
    options: [
      { value: "inter", label: "Inter" },
      { value: "source_sans", label: "Source Sans" },
      { value: "plex_sans", label: "IBM Plex Sans" },
      { value: "fira_sans", label: "Fira Sans" },
      { value: "latin_modern_sans", label: "Latin Modern Sans" },
    ],
  },
];

export const COLOURS: Option<Design["colour"]>[] = [
  { value: "black", label: "Black" },
  { value: "red", label: "Red" },
  { value: "blue", label: "Blue" },
  { value: "green", label: "Green" },
  { value: "plum", label: "Plum" },
  { value: "slate", label: "Slate" },
];

export const SPACINGS: Option<Design["spacing"]>[] = [
  { value: "tight", label: "Tight" },
  { value: "normal", label: "Normal" },
  { value: "airy", label: "Airy" },
];

export const MARGINS: Option<Design["margins"]>[] = [
  { value: "narrow", label: "Narrow" },
  { value: "normal", label: "Normal" },
  { value: "wide", label: "Wide" },
];

export const NAME_PLACES: Option<Design["name"]>[] = [
  { value: "left", label: "Left" },
  { value: "centre", label: "Centred" },
];

export const HEADINGS: Option<Design["headings"]>[] = [
  { value: "small_caps", label: "Small capitals" },
  { value: "capitals", label: "Capitals" },
  { value: "written", label: "As written" },
];

export const PAPERS: Option<Design["paper"]>[] = [
  { value: "a4", label: "A4" },
  { value: "letter", label: "US Letter" },
];

/** What the name of a file says after whose it is and what it is. */
export const FILE_NAMES: Option<Design["file_names"]>[] = [
  { value: "short", label: "No more" },
  { value: "company", label: "Employer" },
  { value: "job", label: "Job and employer" },
];

/** How many pages a CV may have. */
export const PAGE_COUNTS: Option<`${number}` | "any">[] = [
  { value: "any", label: "As needed" },
  { value: "1", label: "1" },
  { value: "2", label: "2" },
  { value: "3", label: "3" },
];

/** How many skills a CV may name, for someone who has so many. */
export function skillCounts(skills: number): Option<`${number}` | "all">[] {
  const fewer = [40, 30, 20].filter((count) => count < skills);
  return [{ value: "all", label: "All" }, ...fewer.map((count) => ({ value: `${count}` as const, label: `${count}` }))];
}

/** What the headings of a CV can be in. */
export const LANGUAGES: Option<DesignPage["language"]>[] = [
  { value: "en", label: "English" },
  { value: "fi", label: "Finnish" },
  { value: "sv", label: "Swedish" },
  { value: "de", label: "German" },
];

/** The parts of a CV with a heading of ours. What people add has one of their own. */
export type Headed = Exclude<CvPart, "own"> | "summary";

/** What we call the parts of a CV, and what their headings usually say in English. */
export const PART_NAMES: Record<CvPart | "summary", string> = {
  summary: "Summary",
  skills: "Skills",
  experience: "Work experience",
  project: "Projects",
  education: "Education",
  certificate: "Certificates",
  publication: "Publications",
  volunteering: "Volunteering",
  languages: "Languages",
  own: "Your own sections",
};

type ReadPart = DesignReading["parts"][number]["part"];

/** What software can find in a CV or a letter. */
const READ_PARTS: Record<ReadPart, string> = {
  ...PART_NAMES,
  contact: "Contact details",
  letter: "The letter",
};

/** "Skills, 21 of 22". Where nobody would count, the numbers only show when something's missing. */
export function readLabel({ part, found, of }: DesignReading["parts"][number]): string {
  const counted = part in PART_NAMES && part !== "summary";
  return counted || found !== of ? `${READ_PARTS[part]}, ${found} of ${of}` : READ_PARTS[part];
}

/** Half points around the usual size of a typeface. */
export const SMALLEST = -4;
export const LARGEST = 4;

/** What makes up the look of a style, and what to call it when someone changed it. The rest is
 * about their CV and their paper, and has nothing to do with a style. */
const LOOK = {
  typeface: "the typeface",
  colour: "the colour",
  size: "the text size",
  headings: "the headings",
  lines: "the lines",
  name: "where your name stands",
  justified: "the right edge",
  spacing: "the spacing",
  margins: "the margins",
  skills_by_kind: "the list of skills",
} satisfies Partial<Record<keyof Design, string>>;

type LookKey = keyof typeof LOOK;
const LOOK_KEYS = Object.keys(LOOK) as LookKey[];

/** Where people choose it, with one of their documents to try it on. */
export function designHref(applicationId: string | null, show: Shown = "cv"): string {
  const params = new URLSearchParams();
  if (applicationId) params.set("for", applicationId);
  if (show === "letter") params.set("show", show);
  return params.size ? `/documents/design?${params}` : "/documents/design";
}

/** The style's own settings, with someone's changes on top. */
export function designOf(styles: DesignPage["styles"], choices: DesignChoices): Design {
  const changes = Object.entries(choices).filter(([, value]) => value !== null && value !== undefined);
  return { ...styles[choices.style], ...Object.fromEntries(changes) };
}

/** Change one thing. What the style has anyway doesn't count as a change. */
export function choose<Key extends keyof Design>(
  styles: DesignPage["styles"],
  choices: DesignChoices,
  key: Key,
  value: Design[Key],
): DesignChoices {
  return { ...choices, [key]: value === styles[choices.style][key] ? null : value };
}

/** What looks different from the way the style comes: "the colour and the margins". */
export function changedLook(styles: DesignPage["styles"], choices: DesignChoices): string {
  const design = designOf(styles, choices);
  const own = styles[choices.style];
  const changed = LOOK_KEYS.filter((key) => design[key] !== own[key]).map((key) => LOOK[key]);
  return new Intl.ListFormat("en-GB", { type: "conjunction" }).format(changed);
}

/** The style as it comes. What's about their CV and their paper stays. */
export function withoutChanges(choices: DesignChoices): DesignChoices {
  return { ...choices, ...Object.fromEntries(LOOK_KEYS.map((key) => [key, null])) };
}

/** The headings they get. A typeface without small capitals has capitals instead. */
export function headingsOf(page: DesignPage, { headings, typeface }: Design): Design["headings"] {
  return headings === "small_caps" && !page.typefaces[typeface].small_caps ? "capitals" : headings;
}

/** "10.5 pt" */
export function points(size: number): string {
  return `${Number(size.toFixed(2))} pt`;
}

/** The size of the text they chose, in points. */
export function sizeOf(page: DesignPage, { typeface, size }: Pick<Design, "typeface" | "size">): number {
  return page.typefaces[typeface].size + size / 2;
}

/** The parts of their CV from top to bottom. With skills by kind, the languages stand under them. */
export function partsOf({ parts, usual_order }: DesignPage, { order, skills_by_kind }: Design): CvPart[] {
  return (order ?? usual_order).filter(
    (part) => parts.includes(part) && !(part === "languages" && skills_by_kind),
  );
}

/** Let a part and the one above it change places, or the one below it. */
export function movePart(page: DesignPage, design: Design, part: CvPart, by: -1 | 1): CvPart[] | null {
  const shown = partsOf(page, design);
  const other = shown[shown.indexOf(part) + by];
  const order = (design.order ?? page.usual_order).map((each) =>
    each === part ? other : each === other ? part : each,
  );
  return order.every((each, index) => each === page.usual_order[index]) ? null : order;
}

/** As long as a heading can be. */
export const LONGEST_HEADING = 40;

/** What stands above a part of the CV when nobody calls it something else. */
export function usualHeading(page: DesignPage, { language }: Design, part: Headed): string {
  return page.headings[language ?? page.language]![part]!;
}

/** What stands above a part of their CV. */
export function headingOf(page: DesignPage, design: Design, part: Headed): string {
  return design.called?.[design.language ?? page.language]?.[part] ?? usualHeading(page, design, part);
}

/** Call a part something else, in the language that the headings are in. Without a text it's what
 * it usually is. */
export function callPart(page: DesignPage, design: Design, part: Headed, heading: string): Design["called"] {
  const language = design.language ?? page.language;
  const text = heading.trim();
  const names = { ...design.called?.[language], [part]: text };
  if (!text || text === usualHeading(page, design, part)) delete names[part];
  const called = { ...design.called, [language]: names };
  if (!Object.keys(names).length) delete called[language];
  return Object.keys(called).length ? called : undefined;
}

/** Whether they changed a heading, in the language that the headings are in. */
export function hasOwnHeadings(page: DesignPage, { called, language }: Design): boolean {
  return Object.keys(called?.[language ?? page.language] ?? {}).length > 0;
}

/** All of them as we'd call them. */
export function withUsualHeadings(page: DesignPage, { called, language }: Design): Design["called"] {
  const rest = { ...called };
  delete rest[language ?? page.language];
  return Object.keys(rest).length ? rest : undefined;
}

/** What the CV they uploaded calls the parts that this one has, from top to bottom. There's nothing
 * to offer when it's in another language, or once they've changed a heading themselves. */
export function uploadedHeadings(page: DesignPage, design: Design): string[] {
  const theirs = page.uploaded_headings[design.language ?? page.language];
  if (!theirs || hasOwnHeadings(page, design)) return [];
  const parts = ["summary" as const, ...partsOf(page, design).filter((part) => part !== "own")];
  return parts.map((part) => theirs[part]).filter((heading) => heading !== undefined);
}

/** With the headings of the CV they uploaded. */
export function withUploadedHeadings(page: DesignPage, { called, language }: Design): Design["called"] {
  const said = language ?? page.language;
  return { ...called, [said]: page.uploaded_headings[said] };
}

/** "2 pages, text at 10.5 pt" */
export function standingOf({ pages, size }: Pick<DesignPreview, "pages" | "size">): string {
  return `${countOf(pages.length, "page")}, text at ${points(size)}`;
}

/** "one page" */
export function inPages(count: number): string {
  return count === 1 ? "one page" : `${["no", "one", "two", "three"][count] ?? count} pages`;
}

/** How many pages we'd suggest, and why. */
export function suggestion({ pages, why }: NonNullable<DesignPreview["advice"]>): string {
  if (!pages) {
    return "That's long. The advice in Finland is two pages at most, so take off what's old or has little to do with the jobs you want.";
  }
  const reasons: Record<typeof why, string> = {
    uploaded: "The CV you uploaded had one, too.",
    early: "That's usual for people who have worked for less than five years.",
    nearly: "Yours is a little longer, and slightly smaller type makes up for that.",
    long: "The advice in Finland is two at most.",
  };
  return `We suggest ${inPages(pages)}. ${reasons[why]}`;
}

export type CouldGo = { why: string; names: string[] };

/** What could go from a CV. Things with the same reason stand together. */
export function couldGo({ spare }: Shorter, pieces: CvPiece[]): CouldGo[] {
  const groups = new Map<string, string[]>();
  for (const { key, why } of spare) {
    const piece = pieces.find((each) => each.key === key);
    if (piece) groups.set(why, [...(groups.get(why) ?? []), piece.name]);
  }
  return [...groups].map(([why, names]) => ({ why, names }));
}

/** What they'd get for taking that off. */
export function withoutThem({ spare, pages }: Shorter, fits: boolean): string {
  const without = `Without ${spare.length === 1 ? "this" : "these"}`;
  return fits ? `${without} there's room for larger type:` : `${without} it fits on ${inPages(pages)}:`;
}

/** "Skills" and "Education", or "Skills" or "Education". */
export function quoted(names: string[], type: "conjunction" | "disjunction" = "conjunction"): string {
  return new Intl.ListFormat("en-GB", { type }).format(names.map((name) => `“${name}”`));
}

/** What someone should know about how their document came out. */
export function notesOn(page: DesignPage, design: Design, preview: DesignPreview, show: Shown): string[] {
  const { size, tighter, fits, advice, nearly_empty: nearlyEmpty, left_out: leftOut, odd_headings: odd } = preview;
  const notes = [];
  if (tighter && fits) {
    const smaller = size < sizeOf(page, design);
    notes.push(
      `${smaller ? `The text is set at ${points(size)}` : "There's a little less space between the lines"} so that it fits on ${inPages(preview.pages.length)}.`,
    );
  }
  // For a CV, the choice of pages says it.
  if (!fits && show === "letter") {
    notes.push("This letter is too long for one page, even in the smallest type that's easy to read.");
  }
  // A suggestion says how to save it.
  if (nearlyEmpty && fits && !advice) {
    notes.push("There's next to nothing on the last page. A smaller size or tighter spacing could save it.");
  }
  if (odd.length) {
    notes.push(`Employers' software goes by the usual headings, and may not know ${quoted(odd, "disjunction")}.`);
  }
  if (leftOut.length) {
    notes.push(
      `The PDF leaves out ${leftOut.join(" ")} because LaTeX's typefaces don't have ${leftOut.length === 1 ? "it" : "them"}.`,
    );
  }
  return notes;
}
