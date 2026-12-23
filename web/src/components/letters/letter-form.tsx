"use client";

import { LoaderCircle, PenLine } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { Field, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { countOf, nextDay, timeLabel } from "@/lib/agent";
import type { LetterInput, WrittenTexts } from "@/lib/api/client";
import { languageName } from "@/lib/languages";

const LENGTHS = [
  { value: "full" as const, label: "Three quarters of a page" },
  { value: "short" as const, label: "Two short paragraphs" },
];

/** What a letter should build on, and a button to have it written. */
export function LetterForm({
  texts,
  language,
  starting,
  error,
  onWrite,
  onOwn,
  onCancel,
}: {
  texts: WrittenTexts;
  /** The ad's. */
  language: string | null;
  starting: boolean;
  error: unknown;
  onWrite: (wanted: LetterInput) => void;
  /** Bring a letter of one's own instead. */
  onOwn?: () => void;
  onCancel?: () => void;
}) {
  const id = useId();
  const { letter, letters_left: left, letters_a_day: aDay } = texts;
  const [ownWords, setOwnWords] = useState(letter?.own_words ?? "");
  const [length, setLength] = useState<"full" | "short">(letter?.short ? "short" : "full");

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!starting && left) onWrite({ own_words: ownWords.trim() || null, short: length === "short" });
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <Field
        id={`${id}-why`}
        label="Why this job?"
        optional
        hint="A sentence or two in your own words. It's what makes a letter yours, and the draft builds on it."
      >
        <Textarea
          id={`${id}-why`}
          aria-describedby={`${id}-why-hint`}
          value={ownWords}
          maxLength={2000}
          placeholder="I pay with your terminal at my local café, and I've wondered what happens after the beep."
          onChange={(event) => setOwnWords(event.target.value)}
          className="min-h-20! field-sizing-content"
        />
      </Field>
      <SingleChoiceChips
        name={`${id}-length`}
        legend="How long?"
        options={LENGTHS}
        value={length}
        onChange={(value) => setLength(value ?? "full")}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={starting || !left}>
          {starting ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <PenLine aria-hidden="true" />}
          Write a draft
        </Button>
        {onOwn ? (
          <Button variant="ghost" onClick={onOwn}>
            I have my own
          </Button>
        ) : null}
        {onCancel ? (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        ) : null}
      </div>
      <Problem error={error} />
      <p className="text-xs leading-relaxed text-fg-muted">
        {left ? (
          <>
            {language && language !== "en" ? `The ad is in ${languageName(language)}. The draft will be in English. ` : ""}A
            model writes it from the ad and your profile, without your name or your contact details. Every sentence is
            checked before you see it.{" "}
            <span className="demo:hidden">{countOf(left, "letter")} left today.</span>
          </>
        ) : (
          <>
            You&apos;ve had today&apos;s {aDay} letters. You get {aDay} more at {timeLabel(nextDay())}.
          </>
        )}
      </p>
    </form>
  );
}
