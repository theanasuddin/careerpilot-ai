import { Fragment, type ReactNode } from "react";

/** The line that every editor puts under a typo. A line under the whole sentence stops at it. */
export const WAVY = "inline-block underline decoration-hue decoration-wavy decoration-1 underline-offset-[0.2em]";

/** A text with a wavy line under each of these words, which are in the order they stand there. */
export function Misspelt({ text, words, from = 0 }: { text: string; words: string[]; from?: number }) {
  const parts: ReactNode[] = [];
  let done = 0;
  for (const word of words) {
    const at = text.indexOf(word, Math.max(from, done));
    if (at < 0) continue;
    parts.push(
      <Fragment key={at}>
        {text.slice(done, at)}
        <span className={WAVY}>{word}</span>
      </Fragment>,
    );
    done = at + word.length;
  }
  return (
    <>
      {parts}
      {text.slice(done)}
    </>
  );
}
