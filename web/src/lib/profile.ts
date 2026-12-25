import { z } from "zod";

import type { LineRange, Profile, ProfileInput, ProfileItem, ProfileItemInput } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";

export type ItemKind = ProfileItem["kind"];
/** A list on the profile. "own" has the sections with a heading of their own. */
export type ListKind = ItemKind | "own";

/** An entry on the profile, or one from a CV that's still being checked. */
export type EditableItem = ProfileItemInput & {
  /** What the API calls it when it's about their CV. One that isn't saved yet has none. */
  key?: string;
  /** The lines of the CV it came from. */
  lines?: LineRange | null;
  /** Fields that don't stand word for word in the CV. */
  unsure?: string[];
};

export const MAX_LINKS = 10;
export const MAX_SKILLS = 100;
export const MAX_LANGUAGES = 20;
const MAX_POINT_LENGTH = 1000;

/** How many entries a list can have. */
export const mostEntries = (kind: ListKind) => (kind === "own" ? 8 : 40);

type KindWords = {
  heading: string;
  /** Shown when the list is empty. For their own sections it's always there. */
  empty: string;
  add: string;
  title: string;
  organization?: string;
  /** Certificates and papers have one date. The rest run from one to another. */
  dates?: "range" | "single";
  ongoing?: string;
  location: boolean;
  link: boolean;
  points: string;
};

export const KIND_ORDER: ItemKind[] = [
  "experience",
  "education",
  "project",
  "certificate",
  "publication",
  "volunteering",
];

export const LIST_ORDER: ListKind[] = [...KIND_ORDER, "own"];

export const KINDS: Record<ListKind, KindWords> = {
  experience: {
    heading: "Experience",
    empty: "Jobs, internships and research positions go here.",
    add: "Add a job",
    title: "Job title",
    organization: "Employer",
    dates: "range",
    ongoing: "I work here now",
    location: true,
    link: false,
    points: "What you did",
  },
  education: {
    heading: "Education",
    empty: "Degrees, exchange studies and long courses go here.",
    add: "Add a degree",
    title: "Degree and field",
    organization: "School",
    dates: "range",
    ongoing: "I study here now",
    location: true,
    link: false,
    points: "Details, such as thesis, grades or courses",
  },
  project: {
    heading: "Projects",
    empty: "Things you built, at work, at school or in your free time.",
    add: "Add a project",
    title: "Project name",
    organization: "Made for or with",
    dates: "range",
    ongoing: "I still work on it",
    location: false,
    link: true,
    points: "What it does and what you did",
  },
  certificate: {
    heading: "Certificates",
    empty: "Certificates, short courses, licences and awards go here.",
    add: "Add a certificate",
    title: "Name",
    organization: "Issued by",
    dates: "single",
    location: false,
    link: true,
    points: "Details",
  },
  publication: {
    heading: "Publications",
    empty: "Papers, articles and talks go here.",
    add: "Add a publication",
    title: "Title",
    organization: "Published in",
    dates: "single",
    location: false,
    link: true,
    points: "Details, such as co-authors",
  },
  volunteering: {
    heading: "Volunteering",
    empty: "Unpaid roles go here.",
    add: "Add a role",
    title: "Role",
    organization: "Organisation",
    dates: "range",
    ongoing: "I do this now",
    location: true,
    link: false,
    points: "What you did",
  },
  own: {
    heading: "Your own sections",
    empty: "Interests, references or anything else with a heading of its own. They only go on your CV. No model gets to see them, and no score depends on them.",
    add: "Add a section",
    title: "Heading",
    location: false,
    link: false,
    points: "What it says",
  },
};

// Dates. CVs often give only the year, so a date is "2024" or "2024-06".

export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function formatDate(value: string): string {
  const [year, month] = value.split("-");
  return month ? `${MONTHS[Number(month) - 1]} ${year}` : year;
}

type Dates = Pick<ProfileItemInput, "start_date" | "end_date" | "is_current">;

/** "Jun 2024 to now", "2021 to 2023", or one date when there is only one. */
export function dateRange({ start_date, end_date, is_current }: Dates): string {
  const start = start_date ? formatDate(start_date) : "";
  if (is_current) return start ? `${start} to now` : "Now";
  const end = end_date ? formatDate(end_date) : "";
  if (start && end) return start === end ? start : `${start} to ${end}`;
  return end || (start && `From ${start}`);
}

// Forms

const tooLong = (max: number) => `Keep it under ${max.toLocaleString("en")} characters.`;
/** One line that can be empty. */
export const text = (max: number) => z.string().trim().max(max, tooLong(max));

/** The API's own rule: what people type, such as "github.com/me", counts as a link. */
export function isWebAddress(value: string): boolean {
  const address = /^[a-z][a-z0-9+.-]*:/i.test(value) ? value : `https://${value}`;
  return /^https?:\/\/[^\s/.]+(?:\.[^\s/.]+)+(?:[/?#]\S*)?$/i.test(address);
}

const NOT_A_LINK = "This doesn't look like a web address.";
/** The API's rule too. */
const PHONE = /^(?:[+(\d][\d\s()./-]{5,})?$/;

export const phoneNumber = text(40).regex(PHONE, "Write it with digits, such as +358 40 123 4567.");
export const webAddress = (max: number) =>
  text(max).refine((value) => value === "" || isWebAddress(value), NOT_A_LINK);

export const aboutSchema = z.object({
  full_name: text(120),
  headline: text(160),
  city: text(80),
  country: text(80),
  phone: phoneNumber,
  summary: text(2000),
  links: z
    .array(z.string().trim().max(500, tooLong(500)).refine(isWebAddress, NOT_A_LINK))
    .max(MAX_LINKS, `Up to ${MAX_LINKS} links.`),
});

export type AboutValues = z.infer<typeof aboutSchema>;

type About = { [Key in keyof Omit<ProfileInput, "links">]?: Profile[Key] } & { links: string[] };

export function toAboutValues(about: About): AboutValues {
  return {
    full_name: about.full_name ?? "",
    headline: about.headline ?? "",
    city: about.city ?? "",
    country: about.country ?? "",
    phone: about.phone ?? "",
    summary: about.summary ?? "",
    links: about.links,
  };
}

export function toProfileInput(values: AboutValues): ProfileInput {
  return {
    full_name: values.full_name || null,
    headline: values.headline || null,
    city: values.city || null,
    country: values.country || null,
    phone: values.phone || null,
    summary: values.summary || null,
    links: values.links,
  };
}

const partialDate = z
  .string()
  .regex(/^(?:(?:19|20)\d\d(?:-(?:0[1-9]|1[0-2]))?)?$/, "Give the year in four digits, such as 2024.");

/** One point per line, as typed or pasted. Bullets in front are dropped. */
export function splitPoints(value: string): string[] {
  return value
    .split("\n")
    .map((line) => line.replace(/^\s*[-*\u2022\u00b7\u2013]\s+/, "").trim())
    .filter(Boolean);
}

const points = (max: number) =>
  z
    .string()
    .refine((value) => splitPoints(value).length <= max, `Up to ${max} lines.`)
    .refine(
      (value) => splitPoints(value).every((point) => point.length <= MAX_POINT_LENGTH),
      `Keep each line under ${MAX_POINT_LENGTH.toLocaleString("en")} characters.`,
    );
const EMPTY = "This can't be empty.";

const itemSchema = z
  .object({
    title: text(200).min(1, EMPTY),
    organization: text(200),
    location: text(200),
    start_date: partialDate,
    end_date: partialDate,
    is_current: z.boolean(),
    url: webAddress(500),
    points: points(25),
  })
  .refine(
    ({ start_date: start, end_date: end, is_current }) =>
      is_current || !start || !end || end.slice(0, start.length) >= start.slice(0, end.length),
    { path: ["end_date"], message: "This is before the start." },
  );

export type ItemValues = z.infer<typeof itemSchema>;

const ownSchema = z.object({
  ...itemSchema.shape,
  title: text(60).min(1, EMPTY),
  points: points(15).refine((value) => splitPoints(value).length > 0, EMPTY),
});

export const schemaFor = (kind: ListKind) => (kind === "own" ? ownSchema : itemSchema);

export const EMPTY_ITEM: ItemValues = {
  title: "",
  organization: "",
  location: "",
  start_date: "",
  end_date: "",
  is_current: false,
  url: "",
  points: "",
};

export function toItemValues(item: ProfileItemInput): ItemValues {
  return {
    title: item.title,
    organization: item.organization ?? "",
    location: item.location ?? "",
    start_date: item.start_date ?? "",
    end_date: item.end_date ?? "",
    is_current: item.is_current,
    url: item.url ?? "",
    points: item.highlights.join("\n"),
  };
}

/** The form doesn't ask whether it's on their CV. */
export function toItemInput(values: ItemValues, onCv = true): ProfileItemInput {
  return {
    title: values.title,
    organization: values.organization || null,
    location: values.location || null,
    start_date: values.start_date || null,
    end_date: values.is_current ? null : values.end_date || null,
    is_current: values.is_current,
    url: values.url || null,
    highlights: splitPoints(values.points),
    on_cv: onCv,
  };
}

/**
 * The API calls a field "items.3.highlights.1" or "sections.0.lines.1". In the form for that entry
 * it's "points".
 */
export function errorForItem(error: unknown, index: number, list = "items"): unknown {
  if (!(error instanceof ApiError)) return error;
  const prefix = `${list}.${index}.`;
  const fields = Object.entries(error.fields)
    .filter(([path]) => path.startsWith(prefix))
    .map(([path, message]) => [
      path.slice(prefix.length).replace(/^(?:highlights|lines)/, "points").replace(/^heading/, "title"),
      message,
    ]);
  return new ApiError(error.status, error.code, error.message, Object.fromEntries(fields));
}

function listOf(words: string[]): string {
  return words.length < 2 ? (words[0] ?? "") : `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`;
}

/** What to look at in an entry that came out of a CV. Null when nothing stands out. */
export function whatToCheck(kind: ListKind, unsure: string[] = []): string | null {
  const names: Record<string, string> = {
    title: KINDS[kind].title.toLowerCase(),
    organization: KINDS[kind].organization?.toLowerCase() ?? "",
    location: "place",
  };
  const reworded = unsure.filter((field) => field in names).map((field) => names[field]);
  const dates = unsure.filter((field) => field === "start_date" || field === "end_date");
  const notes: string[] = [];
  if (reworded.length) {
    notes.push(`Check the ${listOf(reworded)}. Your CV words ${reworded.length > 1 ? "them" : "it"} differently.`);
  }
  if (dates.length) notes.push("Check the dates. One of them couldn't be read.");
  return notes.join(" ") || null;
}
