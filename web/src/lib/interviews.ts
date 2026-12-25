import { z } from "zod";

import type {
  Application,
  FullProfile,
  Interview,
  InterviewInput,
  InterviewQuestion,
  Invitation,
  Moment,
  Preparation,
  Remark,
} from "@/lib/api/client";
import { dateLabel, dayLabel, dayOf, daysUntil, isoDay } from "@/lib/applications";
import { text } from "@/lib/profile";

export type InterviewKind = NonNullable<Interview["kind"]>;
export type Topic = InterviewQuestion["topic"];

export const KINDS = ["video", "phone", "on_site", "recorded", "task"] as const satisfies InterviewKind[];
export const KIND_LABELS: Record<InterviewKind, string> = {
  video: "Video call",
  phone: "Phone call",
  on_site: "At their place",
  recorded: "You record your answers",
  task: "A task or a test",
};
/** What interviews are mostly called, for a press instead of typing. */
export const NAMES = ["First call", "Technical interview", "Meet the team", "Final interview"];
export const LENGTHS = [15, 20, 30, 45, 60, 75, 90, 120, 180, 240];

// When

type When = Pick<Interview, "on" | "at" | "minutes" | "kind">;

/** Nobody waits at the other end, so the day and the time are when it has to be done. */
export function isDue({ kind }: Pick<Interview, "kind">): boolean {
  return kind === "recorded" || kind === "task";
}

/** "14:00" for 60 minutes from "13:00". */
export function endOf(at: string, minutes: number): string {
  const [hour, minute] = at.split(":").map(Number);
  const end = (hour! * 60 + minute! + minutes) % (24 * 60);
  return `${String(Math.floor(end / 60)).padStart(2, "0")}:${String(end % 60).padStart(2, "0")}`;
}

/** "13:00 to 14:00", "13:00" or null. */
export function clockLabel({ at, minutes, kind }: When): string | null {
  if (!at) return null;
  return minutes && !isDue({ kind }) ? `${at} to ${endOf(at, minutes)}` : at;
}

/** "Tomorrow, 13:00 to 14:00", "Mon 28 Dec, 13:00" or "Due tomorrow, 17:00". */
export function whenLabel(interview: When, now: Date = new Date()): string {
  const day = dayLabel(interview.on, now);
  const near = Math.abs(daysUntil(interview.on, now)) <= 1;
  const said = isDue(interview) ? `Due ${near ? day.toLowerCase() : day}` : day;
  return [said, clockLabel(interview)].filter(Boolean).join(", ");
}

/** "in 3 days", for what isn't tomorrow already. */
export function inDays(on: string, now: Date = new Date()): string | null {
  const days = daysUntil(on, now);
  return days > 1 ? `in ${days} days` : null;
}

/** "30 minutes", "1 hour", "1 hour 15 minutes", "2 hours" */
export function lengthLabel(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  const said = [hours ? `${hours} ${hours === 1 ? "hour" : "hours"}` : null, rest ? `${rest} minutes` : null];
  return said.filter(Boolean).join(" ");
}

export function nextOf(interviews: Interview[]): Interview | undefined {
  return interviews.find(({ over }) => !over);
}

/** The last one that's over. */
export function lastOf(interviews: Interview[]): Interview | undefined {
  return interviews.findLast(({ over }) => over);
}

// Where

/** Where calls are held, by a part of the address. */
const CALLS: [string, string][] = [
  ["teams.", "Microsoft Teams"],
  ["meet.google.", "Google Meet"],
  ["zoom.", "Zoom"],
  ["webex.", "Webex"],
  ["whereby.", "Whereby"],
  ["slack.", "Slack"],
  ["skype.", "Skype"],
  ["hirevue.", "HireVue"],
  ["calendly.", "Calendly"],
  ["codility.", "Codility"],
  ["hackerrank.", "HackerRank"],
  ["coderpad.", "CoderPad"],
];

export function isLink(place: string | null): place is string {
  return /^https?:\/\/\S+$/i.test(place ?? "");
}

/** An address as it is, and "Microsoft Teams" for the long link to a call there. */
export function placeName(place: string): string {
  if (!isLink(place)) return place;
  let host = place;
  try {
    host = new URL(place).hostname.replace(/^www\./, "");
  } catch {
    // It stays the way they typed it.
  }
  return CALLS.find(([part]) => `${host}.`.includes(part))?.[1] ?? host;
}

export function mapUrl(place: string): string {
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(place)}`;
}

/** Google Calendar with everything filled in. The person saves it there. */
export function googleCalendarUrl(
  { name, on, at, minutes, place, people, notes, kind }: Omit<Interview, "id" | "over">,
  { company, timezone, page }: { company: string; timezone: string; page: string },
): string {
  const day = on.replaceAll("-", "");
  const next = isoDay(new Date(dayOf(on).getTime() + 36 * 60 * 60 * 1000)).replaceAll("-", "");
  const length = isDue({ kind }) ? 0 : (minutes ?? 60);
  const moment = (time: string) => `${time < at! ? next : day}T${time.replace(":", "")}00`;
  const url = new URL("https://calendar.google.com/calendar/render");
  url.search = new URLSearchParams({
    action: "TEMPLATE",
    text: `${name}, ${company}`,
    dates: at ? `${day}T${at.replace(":", "")}00/${moment(endOf(at, length))}` : `${day}/${next}`,
    ctz: timezone,
    details: [people.length ? `With ${people.join("; ")}` : null, notes, `Your preparation: ${page}`]
      .filter(Boolean)
      .join("\n\n"),
    ...(place ? { location: place } : {}),
  }).toString();
  return url.href;
}

// An invitation

const BLOCKS = "p,div,li,tr,h1,h2,h3,h4,h5,h6,blockquote,table";

/** The words of an invitation with the addresses behind its links: "Join the meeting" alone
 * doesn't say where. */
export function invitationIn(data: Pick<DataTransfer, "getData">): string {
  const text = data.getData("text/plain");
  const html = data.getData("text/html");
  if (!html || html.length > 1_500_000) return text;
  const page = new DOMParser().parseFromString(html, "text/html");
  const links = [...page.querySelectorAll("a[href]")].flatMap((link) => {
    const address = link.getAttribute("href") ?? "";
    const words = link.textContent.replace(/\s+/g, " ").trim();
    return isLink(address) && !text.includes(address) ? [{ words, address }] : [];
  });
  if (!text.trim()) {
    for (const block of page.querySelectorAll(BLOCKS)) block.append("\n");
    for (const line of page.querySelectorAll("br")) line.replaceWith("\n");
  }
  let said = text.trim() ? text : page.body.textContent;
  for (const { words, address } of links) {
    const at = words ? said.indexOf(words) : -1;
    said =
      at < 0
        ? `${said.trimEnd()}\n${words ? `${words}: ` : ""}${address}`
        : `${said.slice(0, at + words.length)} <${address}>${said.slice(at + words.length)}`;
  }
  return said;
}

/** What someone knows about an interview, as the form has it. */
export type Details = Record<Exclude<keyof InterviewInput, "kind">, string> & { kind: InterviewKind | "" };

const MOST_PEOPLE = 10;
const LONGEST_NAME = 120;

const linesOf = (words: string) => words.split("\n").flatMap((line) => line.trim() || []);

export const detailsSchema = z.object({
  name: text(80).min(1, "What is it? First call, for example."),
  kind: z.enum(["", ...KINDS]),
  on: z.string().min(1, "Which day is it?"),
  at: z.string(),
  minutes: z.string(),
  place: text(1000),
  people: z
    .string()
    .refine((said) => linesOf(said).length <= MOST_PEOPLE, `There's room for ${MOST_PEOPLE} people.`)
    .refine((said) => linesOf(said).every((line) => line.length <= LONGEST_NAME), "Only one person on each line."),
  notes: text(2000),
}) satisfies z.ZodType<Details>;

export function detailsOf(interview: Interview | null): Details {
  return {
    name: interview?.name ?? "",
    kind: interview?.kind ?? "",
    on: interview?.on ?? "",
    at: interview?.at ?? "",
    minutes: interview?.minutes ? String(interview.minutes) : "",
    place: interview?.place ?? "",
    people: interview?.people.join("\n") ?? "",
    notes: interview?.notes ?? "",
  };
}

/** The day and the time of one of those that they offer. */
export function whenOf({ on, at, minutes }: Moment): Pick<Details, "on" | "at" | "minutes"> {
  return { on, at: at ?? "", minutes: minutes ? String(minutes) : "" };
}

/** What the invitation says goes in. What it doesn't say stays as it was. */
export function withInvitation(details: Details, { moments, ...said }: Invitation): Details {
  return {
    ...details,
    ...(moments[0] ? whenOf(moments[0]) : {}),
    name: said.name ?? details.name,
    kind: said.kind ?? details.kind,
    place: said.place ?? details.place,
    people: said.people.length ? said.people.join("\n") : details.people,
    notes: said.notes ?? details.notes,
  };
}

export function toInterviewInput({ kind, on, at, minutes, ...said }: Details): InterviewInput {
  return {
    name: said.name,
    kind: kind || null,
    on,
    at: at || null,
    minutes: minutes && !isDue({ kind: kind || null }) ? Number(minutes) : null,
    place: said.place || null,
    people: linesOf(said.people),
    notes: said.notes || null,
  };
}

// The questions

/** What the topics are called on the page. Each group stands where its first question does, so the
 * order of the API decides: before a technical interview, the work comes first. */
const GROUPS: { title: string; topics: Topic[] }[] = [
  { title: "Your own", topics: ["own"] },
  { title: "You and this job", topics: ["opening", "motive"] },
  { title: "The work", topics: ["work", "skill", "gap"] },
  { title: "How you go about things", topics: ["story"] },
  { title: "The practical side", topics: ["language", "practical"] },
];

/** Those of one's own that say why they're there come from another application. */
const groupOf = ({ topic, why }: InterviewQuestion) =>
  topic === "own" && why ? "What others have asked you" : GROUPS.find(({ topics }) => topics.includes(topic))!.title;

export function inGroups(questions: InterviewQuestion[]): { title: string; questions: InterviewQuestion[] }[] {
  const found = new Map<string, InterviewQuestion[]>();
  for (const question of questions) {
    const title = groupOf(question);
    found.set(title, [...(found.get(title) ?? []), question]);
  }
  return [...found].map(([title, theirs]) => ({ title, questions: theirs }));
}

/** What the order of the questions goes by. */
export const FOCUS_WORDS: Record<NonNullable<Preparation["focus"]>, string> = {
  first: "a first interview",
  technical: "a technical interview",
  team: "meeting the team",
  final: "a final interview",
};

/** How many there are in a round of practice. */
export const A_ROUND = 5;

/** Some to practise now: those they haven't done yet, from as many topics as there are, and in the
 * order of the page. Once they're ready for all of them, any will do. */
export function aRound(questions: InterviewQuestion[], most = A_ROUND): InterviewQuestion[] {
  const possible = questions.filter((question) => question.can_practise);
  const open = possible.filter((question) => !question.ready);
  const from = open.length ? open : possible;
  const fewest = from.toSorted((one, other) => one.tries.length - other.tries.length);
  const chosen = new Set<InterviewQuestion>();
  const topics = new Set<Topic>();
  for (const question of fewest) {
    if (chosen.size === most || topics.has(question.topic)) continue;
    topics.add(question.topic);
    chosen.add(question);
  }
  for (const question of fewest) if (chosen.size < most) chosen.add(question);
  return from.filter((question) => chosen.has(question));
}

/** How far they are: "3 of 12 ready". */
export function readyLabel(questions: InterviewQuestion[]): string | null {
  const ready = questions.filter((question) => question.ready).length;
  return ready ? `${ready} of ${questions.length} ready` : null;
}

const wordsOf = (text: string) => text.toLowerCase().match(/[\p{L}\d]{4,}/gu) ?? [];

/** Whether a question says what the line of the ad behind it says, so that it needn't stand there twice. */
export function saysAll(question: string, line: string): boolean {
  const said = new Set(wordsOf(question));
  const words = wordsOf(line);
  return words.filter((word) => said.has(word)).length >= words.length * 0.8;
}

/** "Practised", "Practised twice" */
export function practisedLabel(times: number): string {
  return times < 2 ? "Practised" : times === 2 ? "Practised twice" : `Practised ${times} times`;
}

/** Where to practise: this question, or a round of a few. */
export function practiceHref(applicationId: string, questionId?: string): string {
  return `/applications/${applicationId}/interview/practice${questionId ? `?question=${questionId}` : ""}`;
}

export function withQuestion(preparation: Preparation, question: InterviewQuestion): Preparation {
  const put = (list: InterviewQuestion[]) => {
    const known = list.some(({ id }) => id === question.id);
    return known ? list.map((each) => (each.id === question.id ? question : each)) : [question, ...list];
  };
  return question.topic === "for_them"
    ? {
        ...preparation,
        for_them: preparation.for_them.some(({ id }) => id === question.id)
          ? put(preparation.for_them)
          : [...preparation.for_them, question],
      }
    : { ...preparation, questions: put(preparation.questions) };
}

export function withoutQuestion(preparation: Preparation, id: string): Preparation {
  const rest = (list: InterviewQuestion[]) => list.filter((question) => question.id !== id);
  return { ...preparation, questions: rest(preparation.questions), for_them: rest(preparation.for_them) };
}

// Practice

/** "0:42", "1:05" */
export function timerLabel(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

const WORDS_A_MINUTE = 140;

/** "About 50 seconds aloud", so nobody writes a speech. */
export function aloudLabel(answer: string): string | null {
  const words = answer.trim().split(/\s+/).filter(Boolean).length;
  const seconds = Math.round((words / WORDS_A_MINUTE) * 12) * 5;
  if (seconds < 10) return null;
  const minutes = Math.floor(seconds / 60);
  const said = [minutes ? `${minutes} min` : null, seconds % 60 ? `${seconds % 60} s` : null].filter(Boolean).join(" ");
  return `About ${said} aloud`;
}

export const REMARK_TITLES: Record<Remark["kind"], string> = {
  time: "How long it takes",
  works: "What works",
  change: "What to change",
  fact: "Check this",
};

// Afterwards

const FIRST_NAME = /^[^\s,]+/;

/** "Hello Petra," for one or two people, and "Hello," for a whole table. */
function hello(people: string[]): string {
  const names = people.flatMap((person) => FIRST_NAME.exec(person.trim())?.[0] ?? []);
  return names.length && names.length < 3 ? `Hello ${names.join(" and ")},` : "Hello,";
}

/** A few words of thanks, for the person to change as they like. `about` is something they talked
 * about, which is what makes it theirs. */
export function thankYou(
  { job }: Pick<Application, "job">,
  interview: Pick<Interview, "on" | "people"> | undefined,
  person: Pick<FullProfile, "full_name" | "phone"> | undefined,
  about: string,
  now: Date = new Date(),
): { subject: string; body: string } {
  const near = interview ? { "0": " today", "-1": " yesterday" }[String(daysUntil(interview.on, now))] : "";
  const day = near ?? ` on ${dateLabel(interview!.on, now, { weekday: "long" })}`;
  const stayed = about.trim().replace(/[.\s]+$/, "");
  const body = [
    hello(interview?.people ?? []),
    [
      `Thank you for your time${day}.`,
      stayed ? `I enjoyed talking about ${stayed}.` : null,
      `I now have a clearer picture of the work, and I'd like to go on with it.`,
    ]
      .filter(Boolean)
      .join(" "),
    "If there's anything else you'd like to know, I'm happy to tell you.",
    ["Kind regards,", person?.full_name, person?.phone].filter(Boolean).join("\n"),
  ];
  return { subject: `Thank you for the interview (${job.title})`, body: body.join("\n\n") };
}
