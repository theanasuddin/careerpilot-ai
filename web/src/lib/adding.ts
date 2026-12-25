import { z } from "zod";

import type { FoundAd, Job, JobFactsInput } from "@/lib/api/client";
import { MAX_FILE_BYTES } from "@/lib/documents";
import { EMPLOYMENT_LABELS, WORK_MODE_LABELS, type EmploymentType, type WorkMode } from "@/lib/jobs";
import { phoneNumber, text, webAddress } from "@/lib/profile";

// What someone gives us to add a job from

/** Whatever was typed, pasted, dropped, shared or sent from another tab. */
export type Given =
  // `listedOn` is the page with the list that a link was picked from.
  | { kind: "text"; text: string; html?: string | null; listedOn?: string | null }
  | { kind: "files"; files: File[] }
  | { kind: "page"; url: string; html: string };

// The API takes no more. Formatting is a help and nothing it can't do without.
const LONGEST_HTML = 1_500_000;

/** What was copied, with the formatting that browsers copy along. It says which lines are headings
 * and which are bullets. */
export function copiedIn(data: DataTransfer): { text: string; html: string } {
  const html = data.getData("text/html");
  return { text: data.getData("text/plain"), html: html.length <= LONGEST_HTML ? html : "" };
}

const LINKS = /(?:https?:\/\/|www\.)[^\s<>"']+/gi;
const BARE_ADDRESS = /^[\p{L}\p{N}_-]+(?:\.[\p{L}\p{N}_-]+)+(?:[/?#]\S*)?$/u;
/** What a phone shares has a title before the link, or a sentence. */
const MOST_AROUND_A_LINK = 200;

/** The address in what someone gives us, unless there's an ad around it. The API goes by the same
 * rule and has the last word. */
export function linkIn(said: string): string | null {
  const words = said.trim();
  if (BARE_ADDRESS.test(words)) return words;
  const links = new Set((words.slice(0, 5000).match(LINKS) ?? []).map((link) => link.replace(/[.,;:!?)\]]+$/, "")));
  const [link] = links;
  return links.size === 1 && words.length - link.length <= MOST_AROUND_A_LINK ? link : null;
}

/** Whether someone put an address where they'd search for words. "Node.js" isn't one. */
export function isAddress(words: string): boolean {
  return /^(?:https?:\/\/|www\.)\S+\.\S+$/i.test(words.trim());
}

/** "futurice.com" for "https://www.futurice.com/careers/1234". */
export function siteOf(link: string): string {
  try {
    const { hostname } = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(link) ? link : `https://${link}`);
    return hostname.replace(/^www\./, "");
  } catch {
    return link;
  }
}

/** Where a link leads, for an `href`: to a page on the web, whatever is in it. */
export function pageAt(link: string): string {
  const [, scheme, rest] = /^(?:(https?):\/\/)?([\s\S]*)$/i.exec(link.trim())!;
  return scheme?.toLowerCase() === "http" ? `http://${rest}` : `https://${rest}`;
}

/** Words with only the name of the site in place of each link, for a heading. */
export function withShortLinks(words: string): string {
  return words.replace(LINKS, (link) => {
    const end = /[.,;:!?)\]]*$/.exec(link)![0];
    return siteOf(link.slice(0, link.length - end.length)) + end;
  });
}

/** The page for adding a job, with something to look at right away. */
export function addJobHref({ link, toBoard = false }: { link?: string; toBoard?: boolean } = {}): string {
  const params = new URLSearchParams();
  if (link) params.set("url", link);
  if (toBoard) params.set("to", "board");
  return `/jobs/add${params.size ? `?${params}` : ""}`;
}

/** An ad as plain text, the way someone would have copied it, so that it can be changed. */
export function textOfAd(html: string): string {
  const { body } = new DOMParser().parseFromString(html, "text/html");
  for (const line of body.querySelectorAll("br")) line.replaceWith("\n");
  for (const cell of body.querySelectorAll("td, th")) cell.append(" ");
  for (const item of body.querySelectorAll("li")) {
    item.prepend("- ");
    item.append("\n");
  }
  for (const block of body.querySelectorAll("p, h1, h2, h3, h4, h5, h6, blockquote, pre, ul, ol, table")) {
    block.append(block.closest("li") ? "\n" : "\n\n");
  }
  for (const row of body.querySelectorAll("tr")) row.append("\n");
  return (body.textContent ?? "")
    .replace(/[ \t\u00a0]+/g, " ")
    .replace(/ ?\n ?/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .replace(/(^- .*)\n\n(?=- )/gm, "$1\n")
    .trim();
}

// Files

/** What the button for files offers. Anything can be dropped, and the API says what it can't read. */
export const AD_FILES = ".pdf,.docx,.html,.htm,.mhtml,.mht,.eml,.txt,.md,.url,.webloc,image/*";
/** Several pictures can belong to one ad. */
export const MOST_FILES = 12;

const PICTURE = /\.(?:png|jpe?g|webp|gif|avif|heic|heif|bmp|tiff?)$/i;

export function isPicture({ name, type }: Pick<File, "name" | "type">): boolean {
  return type ? type.startsWith("image/") : PICTURE.test(name);
}

/** What's wrong with files, before they're sent. Null when they can go. */
export function filesProblem(files: Pick<File, "name" | "type" | "size">[]): string | null {
  const pictures = files.every(isPicture);
  if (files.length > 1 && !pictures) return "Add one file at a time. Only pictures can come together.";
  if (files.length > MOST_FILES) return `Up to ${MOST_FILES} pictures at a time.`;
  if (files.some(({ size }) => size === 0)) return "This file is empty.";
  // Pictures are made smaller first.
  if (!pictures && files[0].size > MAX_FILE_BYTES) return "This file is over 4 MB. Copy the ad's text and paste it.";
  return null;
}

/** A link that someone saved or dragged to a folder. It's a small file with the address in it. */
export function isSavedLink({ name }: Pick<File, "name">): boolean {
  return /\.(?:url|webloc)$/i.test(name);
}

// The facts about a job, to check and correct

/** As many people as the API keeps for a job. */
export const MOST_CONTACTS = 4;

const required = (min: number, max: number, missing: string) => text(max).min(min, missing);
const oneOf = <T extends string>(labels: Record<T, string>) => z.enum(["", ...(Object.keys(labels) as T[])]);

export const factsSchema = z.object({
  title: required(2, 200, "Add the job title."),
  company: required(1, 120, "Add the employer."),
  location: text(160),
  work_mode: oneOf<WorkMode>(WORK_MODE_LABELS),
  employment_type: oneOf<EmploymentType>(EMPLOYMENT_LABELS),
  closes_on: z.string(),
  salary: text(120),
  contacts: z
    .array(
      z.object({
        name: text(120),
        role: text(120),
        email: text(200).regex(/^(?:[^\s@<>",;]+@[^\s@<>",;.]+(?:\.[^\s@<>",;.]+)+)?$/, "Write it like name@example.com."),
        phone: phoneNumber,
      }),
    )
    .max(MOST_CONTACTS),
  url: webAddress(2000),
});

export type Facts = z.infer<typeof factsSchema>;

export const NO_CONTACT: Facts["contacts"][number] = { name: "", role: "", email: "", phone: "" };

type Known = Pick<
  FoundAd,
  "title" | "company" | "location" | "work_mode" | "employment_type" | "closes_on" | "salary" | "contacts"
>;

export function toFacts(known: Known, url: string | null): Facts {
  return {
    title: known.title ?? "",
    company: known.company ?? "",
    location: known.location ?? "",
    work_mode: known.work_mode ?? "",
    employment_type: known.employment_type ?? "",
    closes_on: known.closes_on ?? "",
    salary: known.salary ?? "",
    contacts: known.contacts.map(({ name, role, email, phone }) => ({
      name: name ?? "",
      role: role ?? "",
      email: email ?? "",
      phone: phone ?? "",
    })),
    url: url ?? "",
  };
}

/** What a job of one's own says about itself now. */
export function factsOfJob(job: Job): Facts {
  return toFacts({ ...job, company: job.company.name, location: job.location_text }, job.url || null);
}

export function toJobFacts({ contacts, ...facts }: Facts): JobFactsInput {
  return {
    title: facts.title,
    company: facts.company,
    location: facts.location || null,
    work_mode: facts.work_mode || null,
    employment_type: facts.employment_type || null,
    closes_on: facts.closes_on || null,
    salary: facts.salary || null,
    // A line that was added and left empty is nobody.
    contacts: contacts
      .filter((contact) => Object.values(contact).some(Boolean))
      .map(({ name, role, email, phone }) => ({
        name: name || null,
        role: role || null,
        email: email || null,
        phone: phone || null,
      })),
    url: facts.url || null,
  };
}
