"use client";

import { Fragment, type KeyboardEvent, type ReactNode } from "react";

import { Misspelt, WAVY } from "@/components/ui/misspelt";
import { Unbroken } from "@/components/ui/unbroken";
import type { CheckedSentence, WrittenText } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { couldBePlainer, countOpen, isInDoubt, isMisspelt, isOpen, placedLines } from "@/lib/letters";

const MARKS = {
  doubt: "underline decoration-hue decoration-2 underline-offset-[0.3em]",
  plainer: "underline decoration-fg-muted decoration-dotted decoration-2 underline-offset-[0.3em]",
};

function Words({ sentence }: { sentence: CheckedSentence }) {
  if (!isMisspelt(sentence)) return <Unbroken text={sentence.text} />;
  return <Misspelt text={sentence.text} words={sentence.typos.map(({ word }) => word)} />;
}

function Sentence({
  sentence,
  open,
  panelId,
  onToggle,
}: {
  sentence: CheckedSentence;
  open: boolean;
  panelId: string;
  onToggle: () => void;
}) {
  const mark = isInDoubt(sentence) ? "doubt" : couldBePlainer(sentence) ? "plainer" : null;

  function onKeyDown(event: KeyboardEvent) {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    onToggle();
  }

  return (
    // A real button is a box that text can't flow around.
    <span
      role="button"
      tabIndex={0}
      aria-expanded={open}
      aria-controls={open ? panelId : undefined}
      onClick={onToggle}
      onKeyDown={onKeyDown}
      className={cn(
        "cursor-pointer rounded-sm box-decoration-clone transition-colors",
        open ? "bg-hue/15" : "hover:bg-line/70",
        mark && MARKS[mark],
      )}
    >
      <Words sentence={sentence} />
      {isOpen(sentence) ? <span className="sr-only"> (needs a look)</span> : null}
    </span>
  );
}

/** What the lines under some sentences mean. */
export function Legend({ text }: { text: WrittenText }) {
  if (!countOpen(text)) return null;
  return (
    <ul className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-fg-muted">
      {text.in_doubt ? (
        <li>
          <span className={cn(MARKS.doubt, "text-fg")}>Underlined</span> says more than your profile or the ad
        </li>
      ) : null}
      {text.could_be_plainer ? (
        <li>
          <span className={cn(MARKS.plainer, "text-fg")}>Dotted</span> sounds like a machine wrote it
        </li>
      ) : null}
      {text.misspelt ? (
        <li>
          <span className={cn(WAVY, "text-fg")}>Wavy</span> looks like a typo
        </li>
      ) : null}
    </ul>
  );
}

/**
 * A letter or an answer the way it goes out. Every sentence opens a panel under its paragraph
 * that says what it rests on.
 */
export function MarkedText({
  text,
  open = null,
  panelId = "",
  onOpen,
  children,
}: {
  text: WrittenText;
  /** The place of the sentence with its panel open. */
  open?: number | null;
  panelId?: string;
  /** Left out, the text is only there to read. In one that couldn't be checked, a sentence has
   * nothing to show, so it only opens when it needs a look. */
  onOpen?: (place: number | null) => void;
  /** The panel. */
  children?: ReactNode;
}) {
  return (
    <div
      className={cn(
        "rounded-lg bg-input text-[0.9375rem] leading-[1.75] text-fg ring-1 ring-line [overflow-wrap:anywhere]",
        // A letter looks like a page, and an answer like the box it goes in.
        text.kind === "letter" ? "px-5 py-6 sm:px-8 sm:py-8" : "px-4 py-3 sm:px-5 sm:py-4",
      )}
    >
      <div className={cn("max-w-[64ch]", text.kind === "letter" && "mx-auto")}>
        {placedLines(text).map(({ line, first }, index) => {
          const places = line.sentences.map((_, offset) => first + offset);
          return (
            <Fragment key={index}>
              <p lang={text.language} className={cn(line.gap && "mt-4")}>
                {line.sentences.map((sentence, offset) => (
                  <Fragment key={offset}>
                    {offset ? " " : null}
                    {line.kind === "text" && onOpen && (text.checked || isOpen(sentence)) ? (
                      <Sentence
                        sentence={sentence}
                        open={open === places[offset]}
                        panelId={panelId}
                        onToggle={() => onOpen(open === places[offset] ? null : places[offset]!)}
                      />
                    ) : (
                      <Words sentence={sentence} />
                    )}
                  </Fragment>
                ))}
              </p>
              {line.kind === "text" && open !== null && places.includes(open) ? children : null}
            </Fragment>
          );
        })}
      </div>
    </div>
  );
}
