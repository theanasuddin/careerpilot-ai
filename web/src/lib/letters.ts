import type { CheckedSentence, WrittenText } from "@/lib/api/client";
import { paperName } from "@/lib/paper";

/** A claim that nothing backs up, and that the person hasn't vouched for. */
export function isInDoubt({ doubts, vouched }: Pick<CheckedSentence, "doubts" | "vouched">): boolean {
  return doubts.length > 0 && !vouched;
}

/** Something that sounds like a machine wrote it, and that the person hasn't kept. */
export function couldBePlainer({ habits, kept }: Pick<CheckedSentence, "habits" | "kept">): boolean {
  return habits.length > 0 && !kept;
}

/** A word in it looks like a typo, and the person hasn't kept the sentence. */
export function isMisspelt({ typos, kept }: Pick<CheckedSentence, "typos" | "kept">): boolean {
  return typos.length > 0 && !kept;
}

export function isOpen(sentence: CheckedSentence): boolean {
  return isInDoubt(sentence) || couldBePlainer(sentence) || isMisspelt(sentence);
}

/** The sentences that were checked, in order. The greeting and the end aren't among them. */
export function checkedSentences({ lines }: Pick<WrittenText, "lines">): CheckedSentence[] {
  return lines.filter(({ kind }) => kind === "text").flatMap(({ sentences }) => sentences);
}

/** The place of the next sentence that needs a look, starting at `from` and going round. */
export function nextOpen(sentences: CheckedSentence[], from = 0): number | null {
  const open = sentences.flatMap((sentence, place) => (isOpen(sentence) ? [place] : []));
  return open.find((place) => place >= from) ?? open[0] ?? null;
}

type OpenCounts = Pick<WrittenText, "in_doubt" | "could_be_plainer" | "misspelt">;

/** How many things there are to settle. */
export function countOpen({ in_doubt, could_be_plainer, misspelt }: OpenCounts): number {
  return in_doubt + could_be_plainer + misspelt;
}

/** "2 sentences say more than your profile or the ad, 1 sounds like a machine wrote it, and 1 has a
 * typo." */
export function openLabel({ in_doubt, could_be_plainer, misspelt }: OpenCounts): string {
  const said = [
    { count: in_doubt, one: "says more than your profile or the ad", more: "say more than your profile or the ad" },
    { count: could_be_plainer, one: "sounds like a machine wrote it", more: "sound like a machine wrote them" },
    { count: misspelt, one: "has a typo", more: "have a typo" },
  ]
    .filter(({ count }) => count)
    .map(({ count, one, more }, index) => {
      const sentences = index ? "" : count === 1 ? " sentence" : " sentences";
      return `${count}${sentences} ${count === 1 ? one : more}`;
    });
  const last = said.pop() ?? "";
  return said.length ? `${said.join(", ")}, and ${last}.` : `${last}.`;
}

/** What someone's letter is called as a file: "Mira Lind, cover letter, Tulva". */
export function letterName(person: string | null, company: string): string {
  return paperName(person, "cover letter", company);
}

/** The letter and the CV in one file. */
export function applicationName(person: string | null, company: string): string {
  return paperName(person, "application", company);
}

/** Words the way the API counts them, for a text that's still being typed. */
export function countWords(text: string): number {
  return text.match(/[\p{L}\p{N}_]+(?:[-'\u2019./+#&]+[\p{L}\p{N}_]+)*[+#]*/gu)?.length ?? 0;
}

/** Characters the way the API and most forms count them, spaces included. */
export function countChars(text: string): number {
  return Array.from(text.trim()).length;
}

/** "412 of 500 characters", or "512 characters, 12 more than the form takes". */
export function charsLabel(chars: number, most: number | null): string {
  const count = (of: number) => of.toLocaleString("en");
  const characters = most === 1 || (most === null && chars === 1) ? "character" : "characters";
  if (most === null) return `${count(chars)} ${characters}`;
  if (chars > most) return `${count(chars)} characters, ${count(chars - most)} more than the form takes`;
  return `${count(chars)} of ${count(most)} characters`;
}

/** The lines of a text, each with the place of its first sentence among those that were checked. */
export function placedLines({ lines }: Pick<WrittenText, "lines">): { line: WrittenText["lines"][number]; first: number }[] {
  let next = 0;
  return lines.map((line) => {
    const first = next;
    if (line.kind === "text") next += line.sentences.length;
    return { line, first };
  });
}
