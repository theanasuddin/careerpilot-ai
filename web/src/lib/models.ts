import type { ModelChoices, OfferedModel, SharedModel, WorkKind } from "@/lib/api/client";

import { safeNextPath } from "./redirect";

/** What a model does for someone: in the settings, in a sentence, over the list to pick from, what
 * its price is for, and how much of a day's free questions that takes. */
export const WORK: Record<WorkKind, Record<"label" | "words" | "title" | "one" | "takes", string>> = {
  writing: {
    label: "Letters and answers",
    words: "letters",
    title: "A model for your letters and answers",
    one: "a letter",
    takes: "A letter takes one to three.",
  },
  cv: {
    label: "Suggestions for your CV",
    words: "your CV",
    title: "A model for suggestions on your CV",
    one: "a CV",
    takes: "A CV takes one or two.",
  },
  interview: {
    label: "Interview practice",
    words: "interview practice",
    title: "A model for your interview practice",
    one: "an answer",
    takes: "An answer takes one.",
  },
  agent: {
    label: "The agent",
    words: "the agent",
    title: "A model for the agent",
    one: "a goal",
    takes: "A goal takes up to 16.",
  },
};
export const KINDS = Object.keys(WORK) as WorkKind[];

export const AUTOMATIC = "Automatic";

export type Work = ModelChoices["work"][number];

/** The model someone picked for a kind of work, or that it's left to us. */
export function nameOf(work: Work): string {
  return work.picked?.title ?? AUTOMATIC;
}

/** Who does it when it's left to us: "Qwen 3.8 27B, or gpt-oss-120b when it's busy". */
export function usually([first, ...others]: SharedModel[]): string {
  if (!first) return "";
  return others.length ? `${first.title}, or ${listed(others)} when it's busy` : first.title;
}

function listed(models: SharedModel[]): string {
  return models.map((model) => model.title).join(" or ");
}

/** What a shared one is good at: "Our pick for your CV and the agent". */
export function ourPickFor({ work }: ModelChoices, name: string): string | null {
  const words = work.filter(({ usual }) => usual[0]?.name === name).map(({ kind }) => WORK[kind].words);
  return words.length ? `Our pick for ${words.join(", ").replace(/, ([^,]+)$/, " and $1")}` : null;
}

/** What happens with what they picked. */
export function aboutPick({ picked, usual }: Work): string {
  if (!picked) return usually(usual);
  if (picked.own) return "Through your OpenRouter account";
  const others = usual.filter((model) => model.name !== picked.name);
  return others.length ? `Free, with ${listed(others)} when it's busy` : "Free";
}

/** The model they've picked for one kind of work, when all the others are still left to us. */
export function onlyPick({ work }: ModelChoices): Work["picked"] {
  const picks = work.flatMap(({ picked }) => picked ?? []);
  return picks.length === 1 ? picks[0]! : null;
}

/** About what one of them costs: "about 4 cents", in US dollars like everything at OpenRouter. */
export function priceOf(model: OfferedModel, kind: WorkKind): string {
  if (model.free) return "free";
  const cents = (model.costs[kind] ?? 0) * 100;
  if (cents < 1) return "under a cent";
  if (cents >= 99.5) return `about ${dollars(cents / 100)}`;
  const whole = Math.round(cents);
  return `about ${whole} ${whole === 1 ? "cent" : "cents"}`;
}

/** "$0.42", and "under a cent" for what would look like nothing. */
export function dollars(amount: number): string {
  if (amount > 0 && amount < 0.01) return "under a cent";
  return `$${amount.toFixed(2)}`;
}

/** Whether a model has all the words someone types, wherever they stand in its name. */
export function fits(words: string, texts: string[]): boolean {
  const all = texts.join(" ").toLowerCase();
  return words
    .toLowerCase()
    .split(/\s+/)
    .every((word) => all.includes(word));
}

// Connecting an account. OpenRouter sends people back with a code, which is worth nothing without
// what this browser has kept to itself (OAuth with PKCE).

/** What they were about to pick when they found out that it takes an account. */
export type Wanted = { kinds: WorkKind[]; name: string; title: string };

type Kept = {
  state: string;
  verifier: string;
  until: number;
  /** The page they came from. */
  back: string;
  wanted?: Wanted;
};

const KEPT = "landswell-connecting";
/** Whoever makes an account there first has to wait for an email. */
const MINUTES = 15;
/** Where OpenRouter sends them back to. */
export const ARRIVAL_PATH = "/settings/openrouter";
export const MODELS_PATH = "/settings#models";

/** The address of OpenRouter's page that asks them. The tab they come back in can be another one,
 * so what it has to know is kept for all of them. */
export async function askingAddress(connectAt: string, back: string, wanted?: Wanted): Promise<string> {
  const kept: Kept = { state: secret(16), verifier: secret(32), until: Date.now() + MINUTES * 60_000, back, wanted };
  localStorage.setItem(KEPT, JSON.stringify(kept));
  const url = new URL(connectAt);
  url.search = new URLSearchParams({
    callback_url: `${window.location.origin}${ARRIVAL_PATH}`,
    code_challenge: await fingerprint(kept.verifier),
    code_challenge_method: "S256",
    state: kept.state,
    key_label: "Landswell",
  }).toString();
  return url.toString();
}

export type Answer =
  | { code: string; verifier: string; back: string; wanted?: Wanted }
  /** They said no, or it isn't an answer to anything that this browser asked. */
  | { code: null; back: string };

/** What someone came back with. It's good for one time. */
export function takeAnswer(params: URLSearchParams): Answer {
  const kept = readKept();
  localStorage.removeItem(KEPT);
  const back = safeNextPath(kept?.back, MODELS_PATH);
  const code = params.get("code");
  if (!code || !kept || kept.until < Date.now() || params.get("state") !== kept.state) return { code: null, back };
  return { code, verifier: kept.verifier, back, wanted: kept.wanted };
}

function readKept(): Kept | null {
  try {
    return JSON.parse(localStorage.getItem(KEPT) ?? "null") as Kept | null;
  } catch {
    return null;
  }
}

function secret(bytes: number): string {
  return inAnAddress(crypto.getRandomValues(new Uint8Array(bytes)));
}

async function fingerprint(text: string): Promise<string> {
  return inAnAddress(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text))));
}

/** Base 64 with the signs that an address can have. */
function inAnAddress(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .replaceAll("=", "");
}
