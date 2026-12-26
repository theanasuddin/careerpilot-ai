"use client";

import { useId, type ReactNode } from "react";

import { Card, CardHeader } from "@/components/ui/card";
import type { WritingChoices, WritingPage } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { goTo } from "@/lib/go-to";
import { TONE_NAMES } from "@/lib/writing";

type ToneChoice = WritingPage["usual"];

function Choice({
  value,
  title,
  checked,
  disabled,
  example,
  onPick,
  children,
}: {
  value: ToneChoice;
  title: string;
  checked: boolean;
  disabled?: boolean;
  /** The same piece of work in each tone, so that they can be told apart. */
  example?: string;
  onPick: () => void;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div
      className={cn(
        "relative flex gap-3 p-4 transition-colors first:rounded-t-lg last:rounded-b-lg has-[input:focus-visible]:outline-2 has-[input:focus-visible]:-outline-offset-2 has-[input:focus-visible]:outline-hue",
        checked ? "bg-hue/5" : !disabled && "hover:bg-surface",
      )}
    >
      <input
        id={id}
        type="radio"
        name="tone"
        value={value}
        checked={checked}
        disabled={disabled}
        aria-describedby={`${id}-about`}
        onChange={onPick}
        className="sr-only"
      />
      <span
        aria-hidden="true"
        className={cn(
          "mt-0.5 grid size-4 shrink-0 place-items-center rounded-full ring-1 ring-inset",
          checked ? "bg-accent-fill ring-accent-fill" : "ring-field",
        )}
      >
        {checked ? <span className="size-1.5 rounded-full bg-white" /> : null}
      </span>
      <div
        className={cn(
          "grid min-w-0 flex-1 grid-cols-1 gap-x-8 gap-y-2",
          example && "md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]",
        )}
      >
        <div className="space-y-1">
          {/* The whole row is the label's target. */}
          <label
            htmlFor={id}
            className={cn(
              "block text-sm font-medium leading-tight after:absolute after:inset-0",
              disabled ? "text-fg-muted" : "cursor-pointer text-fg",
            )}
          >
            {title}
          </label>
          <p id={`${id}-about`} className="text-sm leading-relaxed text-fg-muted">
            {children}
          </p>
        </div>
        {example ? (
          <blockquote className="self-center border-l-2 border-line pl-3 text-sm leading-relaxed text-fg">
            {example}
          </blockquote>
        ) : null}
      </div>
    </div>
  );
}

/** What a new letter sounds like when nobody says anything else. */
export function TonePicker({
  page,
  choices,
  onChoose,
}: {
  page: WritingPage;
  choices: WritingChoices;
  onChoose: (choices: WritingChoices) => void;
}) {
  const titleId = useId();
  const { tones, found } = page;
  // The API says what holds without a choice, and until there's enough to write like them.
  const usual: ToneChoice = choices.tone === "own" && !found ? "ad" : (choices.tone ?? (found ? "own" : "ad"));
  const pick = (tone: ToneChoice) => () => onChoose({ ...choices, tone });

  function toTexts() {
    const section = document.getElementById("own");
    goTo(section?.querySelector<HTMLElement>("textarea"), { section });
  }

  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="Tone"
        description="For new letters and answers. You can pick another one for each letter."
      />
      <div role="radiogroup" aria-labelledby={titleId} className="divide-y divide-line rounded-lg ring-1 ring-line">
        <Choice value="own" title={TONE_NAMES.own} checked={usual === "own"} disabled={!found} onPick={pick("own")}>
          {found ? (
            "The way you write yourself, going by your own texts below."
          ) : (
            <>
              The way you write yourself.{" "}
              <button
                type="button"
                onClick={toTexts}
                className="relative z-10 font-medium text-accent-text underline-offset-4 hover:underline"
              >
                Add something you wrote
              </button>{" "}
              for it first.
            </>
          )}
        </Choice>
        <Choice value="ad" title="Whatever suits the ad" checked={usual === "ad"} onPick={pick("ad")}>
          One of the five below, going by the employer and how the ad is written. You see which one it is, and why, before
          a letter is written.
        </Choice>
        {tones.map((tone) => (
          <Choice
            key={tone.name}
            value={tone.name}
            title={tone.title}
            checked={usual === tone.name}
            example={tone.example}
            onPick={pick(tone.name)}
          >
            {tone.says} {tone.suits}
          </Choice>
        ))}
      </div>
    </Card>
  );
}
