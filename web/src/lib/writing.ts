import type { Manner, Opening, VoiceName, WritingChoices, WrittenText, WrittenTexts } from "@/lib/api/client";

/** What each tone is called where there's no room to describe it. */
export const TONE_NAMES: Record<VoiceName, string> = {
  own: "Like you",
  plain: "Plain",
  warm: "Warm",
  confident: "Confident",
  formal: "Formal",
  lively: "Lively",
};

/** "This one begins with ..." */
export const BEGINS_WITH: Record<Opening, string> = {
  them: "what they do",
  work: "your closest work",
  reason: "why you want this job",
};

/** "This one ..." */
const SOUNDS: Record<VoiceName, string> = {
  own: "sounds like you",
  plain: "is plain",
  warm: "is warm",
  confident: "is confident",
  formal: "is formal",
  lively: "is lively",
};

const ALL_TONES = Object.keys(TONE_NAMES) as VoiceName[];

/** These tones to pick from, the person's own way first. */
export function toneOptions(tones: Iterable<VoiceName>): { value: VoiceName; label: string }[] {
  const wanted = new Set(tones);
  return ALL_TONES.filter((name) => wanted.has(name)).map((name) => ({ value: name, label: TONE_NAMES[name] }));
}

/** The tones a letter can have. Their own way takes a text or two of theirs. */
export function tonesFor({ has_own_tone: hasOwn }: Pick<WrittenTexts, "has_own_tone">) {
  return toneOptions(ALL_TONES.filter((name) => hasOwn || name !== "own"));
}

/** The tones that the demo has a recording for. */
export function recordedTones(recorded: WrittenTexts["recorded"]): VoiceName[] {
  const there = new Set(recorded?.takes.map(({ tone }) => tone));
  return ALL_TONES.filter((name) => there.has(name));
}

/** What to say about the picked tone: why it suits the ad, or which one would. */
export function toneHint({ suits }: Pick<WrittenTexts, "suits">, picked: VoiceName): string {
  // Plain goes with everything, so its reason is all there is to say, and only when it's picked.
  if (suits.tone === "plain") return picked === "plain" ? suits.why : "";
  return picked === suits.tone
    ? `It suits this ad. ${suits.why}`
    : `${TONE_NAMES[suits.tone]} would suit this ad. ${suits.why}`;
}

/** "in a warm tone", for a draft. */
export function inTone(tone: VoiceName): string {
  return tone === "own" ? "in your own style" : `in a ${tone} tone`;
}

/** Another way to begin the letter that's there. */
export function otherOpening({ opens, own_words: ownWords }: Pick<WrittenText, "opens" | "own_words">): Opening {
  const ways: Opening[] = ownWords ? ["them", "reason", "work"] : ["them", "work"];
  return ways[(ways.indexOf(opens ?? "them") + 1) % ways.length]!;
}

/** Whether there are two drafts to choose from: a model wrote both, there's something that tells
 * them apart, and nobody has approved either of them. A mix of the two is a choice already. */
export function isOneOfTwo(text: Pick<WrittenText, "kind" | "made_by" | "status"> & Versions): boolean {
  const { kind, status, made_by: madeBy, before } = text;
  if (kind !== "letter" || status !== "draft" || !madeBy || !before?.made_by || before.was_approved) return false;
  const { tones, openings } = apart(text);
  return Boolean(tones || openings);
}

type Versions = Pick<WrittenText, "tone" | "opens" | "before">;

/** Where the letter of an application stands next to the version before it. */
export const compareHref = (applicationId: string) => `/applications/${applicationId}/compare`;

/** What isn't the same about a letter and the version before it. */
function apart({ tone, opens, before }: Versions) {
  return {
    tones: tone && before?.tone && tone !== before.tone ? ([tone, before.tone] as const) : null,
    openings: opens && before?.opens && opens !== before.opens ? ([opens, before.opens] as const) : null,
  };
}

/** "This one begins with what they do, the other with your closest work." Nothing when nothing
 * tells them apart. */
export function tellApart(text: Versions): string {
  const { tones, openings } = apart(text);
  if (tones && openings) {
    const said = [0, 1].map((n) => `${SOUNDS[tones[n]!]} and begins with ${BEGINS_WITH[openings[n]!]}`);
    return `This one ${said[0]}. The other ${said[1]}.`;
  }
  if (tones) return `This one ${SOUNDS[tones[0]]}, and the other ${SOUNDS[tones[1]]}.`;
  if (openings) return `This one begins with ${BEGINS_WITH[openings[0]]}, the other with ${BEGINS_WITH[openings[1]]}.`;
  return "";
}

/** What's special about each of the two, for when they stand next to each other. */
export function describeVersions(text: Versions): [string, string] {
  const { tones, openings } = apart(text);
  const said = (n: 0 | 1) => {
    const words = [tones && TONE_NAMES[tones[n]], openings && `begins with ${BEGINS_WITH[openings[n]]}`]
      .filter(Boolean)
      .join(", ");
    return words.charAt(0).toUpperCase() + words.slice(1);
  };
  return [said(0), said(1)];
}

type Lines = Pick<WrittenText, "lines">;

/** The paragraphs of a letter between the greeting and the end, the way the API takes them. */
export function paragraphsOf({ lines }: Lines): string[] {
  return paragraphLines({ lines }).map((paragraph) =>
    paragraph.map(({ sentences }) => sentences.map(({ text }) => text).join(" ")).join("\n"),
  );
}

/** The same with everything that the checks say about their sentences. */
export function paragraphLines({ lines }: Lines): WrittenText["lines"][] {
  const found: WrittenText["lines"][] = [];
  for (const line of lines) {
    if (line.kind !== "text") continue;
    const last = found.at(-1);
    if (last && !line.gap) last.push(line);
    else found.push([line]);
  }
  return found;
}

type Paragraph = WrittenText["lines"];

/** Whether two paragraphs rest on much the same lines of the profile. */
function sameWork(some: Paragraph | undefined, other: Paragraph | undefined): boolean {
  const [first, second] = [some, other].map(
    (lines) => new Set(lines?.flatMap(({ sentences }) => sentences.flatMap(({ profile }) => profile.map(({ text }) => text)))),
  ) as [Set<string>, Set<string>];
  const shared = [...first].filter((line) => second.has(line)).length;
  return shared > 0 && shared * 2 >= Math.min(first.size, second.size);
}

/** Two rows of a mix that tell about the same work, once from each draft. A draft that comes back
 * to something by itself does so on purpose: its end offers to show what its beginning is about. */
export function toldTwice(drafts: Paragraph[][], picked: number[]): [number, number] | null {
  for (const [row, from] of picked.entries()) {
    for (const [offset, other] of picked.slice(row + 1).entries()) {
      const later = row + 1 + offset;
      if (from === other || !sameWork(drafts[from]?.[row], drafts[other]?.[later])) continue;
      if (!drafts.some((draft) => sameWork(draft[row], draft[later]))) return [row, later];
    }
  }
  return null;
}

/** Something about how they write that they can put right. */
export type Correctable = Exclude<keyof WritingChoices["says"], "favourites">;

/** What holds: what they say, or else what we found. */
export function holds<Key extends Correctable>(found: Manner, says: WritingChoices["says"], key: Key) {
  return says[key] ?? found[key];
}

/** Without what's the same as we found, so that a new text of theirs can still change it. */
export function correct<Key extends Correctable>(
  { found, choices }: { found: Manner; choices: WritingChoices },
  key: Key,
  value: NonNullable<WritingChoices["says"][Key]>,
): WritingChoices {
  return { ...choices, says: { ...choices.says, [key]: value === found[key] ? null : value } };
}

export function hasCorrections({ says }: Pick<WritingChoices, "says">): boolean {
  return Object.values(says).some((value) => value !== null && value !== undefined);
}
