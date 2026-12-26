import { isPicture } from "@/lib/adding";
import type { Attachment, AttachmentKind, Spot } from "@/lib/api/client";
import { fileSize, MAX_FILE_BYTES } from "@/lib/documents";

/** Certificates, diplomas, references and work samples. People know them as documents, but in the
 * code those are the CVs that they upload. */

type Words = {
  label: string;
  /** What the title says about this kind. */
  title: string;
  /** Who it's from, unless that's nobody's business. */
  issuer: string | null;
  like: string;
};

export const ATTACHMENT_KINDS: Record<AttachmentKind, Words> = {
  work_certificate: {
    label: "Work certificate",
    title: "Your job there",
    issuer: "Employer",
    like: "Software Developer",
  },
  diploma: {
    label: "Degree certificate",
    title: "Degree",
    issuer: "University or school",
    like: "Master of Science, Computer Science",
  },
  transcript: {
    label: "Transcript of records",
    title: "Degree programme",
    issuer: "University or school",
    like: "Computer Science",
  },
  certificate: {
    label: "Certificate of a course or an exam",
    title: "What it's for",
    issuer: "Who gave it to you",
    like: "Kubernetes for Developers",
  },
  language: {
    label: "Language certificate",
    title: "Test and language",
    issuer: "Who gave it to you",
    like: "YKI, Finnish",
  },
  reference: {
    label: "Reference letter",
    title: "What it's about",
    issuer: "Who it's from",
    like: "Software Developer",
  },
  work_sample: {
    label: "Work sample",
    title: "What it's called",
    issuer: null,
    like: "Bus times on a map",
  },
  other: { label: "Something else", title: "What it is", issuer: "Who it's from", like: "Military record" },
};

export const KIND_OPTIONS = Object.keys(ATTACHMENT_KINDS) as AttachmentKind[];

/** What anyone can read who gets the file. */
export const SHOWS: Record<Attachment["shows"][number], string> = {
  identity_code: "your personal identity code",
  birth_date: "your date of birth",
};

export const joined = (names: string[]) =>
  names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;

/** "1 page, 62 KB" */
export function sizeLabel({ pages, size_bytes }: { pages: number; size_bytes: number }): string {
  return `${pages} ${pages === 1 ? "page" : "pages"}, ${fileSize(size_bytes)}`;
}

/** Whether a date can go to the API: a year, or a month with its year. */
export function isDate(value: string): boolean {
  return /^(?:19|20)\d\d(?:-(?:0[1-9]|1[0-2])(?:-\d\d)?)?$/.test(value);
}

// Files on their way here

export const ATTACHMENT_FILES = ".pdf,image/jpeg,image/png,image/webp";
/** What fits through the API. A PDF that's larger goes straight to where the files are kept. */
export const MAX_LARGE_BYTES = 20_000_000;
/** Photos of one document. */
export const MOST_PHOTOS = 12;

export type Chosen = { pdfs: File[]; photos: File[] };

const isPdf = ({ name, type }: Pick<File, "name" | "type">) =>
  type === "application/pdf" || /\.pdf$/i.test(name);

/** PDFs on one side and photos on the other, or what's wrong with one of them. */
export function sortedOut(files: File[]): Chosen | string {
  const pdfs = files.filter(isPdf);
  const photos = files.filter((file) => !isPdf(file) && isPicture(file));
  const other = files.find((file) => !pdfs.includes(file) && !photos.includes(file));
  if (other) {
    return /\.docx?$/i.test(other.name)
      ? `${other.name} is a Word file. Save it as a PDF, so that it looks the same for everybody.`
      : `${other.name} is neither a PDF nor a photo.`;
  }
  const empty = files.find(({ size }) => size === 0);
  if (empty) return `${empty.name} is empty.`;
  const large = pdfs.find(({ size }) => size > MAX_LARGE_BYTES);
  if (large) return `${large.name} is over 20 MB. Save it with smaller pictures and try again.`;
  return { pdfs, photos };
}

export const isLarge = (file: File) => file.size > MAX_FILE_BYTES;

// Black bars

const clamp = (value: number) => Math.min(1, Math.max(0, value));
/** Smaller than this, it was a click. */
const SMALLEST = 0.008;

export type Point = { x: number; y: number };

/** The box between two corners, in parts of the page. Null for a mere click. */
export function boxBetween(page: number, a: Point, b: Point): Spot | null {
  const box = {
    page,
    left: clamp(Math.min(a.x, b.x)),
    top: clamp(Math.min(a.y, b.y)),
    right: clamp(Math.max(a.x, b.x)),
    bottom: clamp(Math.max(a.y, b.y)),
    kind: null,
  };
  return box.right - box.left < SMALLEST || box.bottom - box.top < SMALLEST ? null : box;
}

/** How far an arrow key goes. */
const STEP = 0.01;

/** Where a bar is after a key: the arrows move it, and with Shift they change its size. Null when
 * the key means something else. */
export function moved(spot: Spot, key: string, resize: boolean): Spot | null {
  const by = { ArrowLeft: [-STEP, 0], ArrowRight: [STEP, 0], ArrowUp: [0, -STEP], ArrowDown: [0, STEP] }[key];
  if (!by) return null;
  const [x, y] = by;
  if (resize) {
    const right = clamp(Math.max(spot.left + STEP, spot.right + x));
    const bottom = clamp(Math.max(spot.top + STEP, spot.bottom + y));
    return { ...spot, right, bottom };
  }
  // It stops at the edge and keeps its size.
  const dx = Math.max(-spot.left, Math.min(1 - spot.right, x));
  const dy = Math.max(-spot.top, Math.min(1 - spot.bottom, y));
  return { ...spot, left: spot.left + dx, right: spot.right + dx, top: spot.top + dy, bottom: spot.bottom + dy };
}

/** Whether nearly all of a place is under one of the bars. The API goes by the same rule. */
export function isUnder(spot: Spot, bars: Spot[]): boolean {
  const slack = 0.003;
  return bars.some(
    (bar) =>
      bar.page === spot.page &&
      bar.left <= spot.left + slack &&
      bar.top <= spot.top + slack &&
      bar.right >= spot.right - slack &&
      bar.bottom >= spot.bottom - slack,
  );
}
