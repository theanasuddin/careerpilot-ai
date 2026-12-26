"use client";

import { RotateCcw } from "lucide-react";
import { useId, type ReactNode } from "react";

import { ChoiceRow } from "@/components/design/choice-row";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { TagInput } from "@/components/ui/tag-input";
import type { Manner, WritingChoices } from "@/lib/api/client";
import { correct, hasCorrections, holds } from "@/lib/writing";

const LENGTHS = [
  { value: "short" as const, label: "Short" },
  { value: "medium" as const, label: "Medium" },
  { value: "long" as const, label: "Long" },
];
const SHORT_FORMS = [
  { value: "always" as const, label: "Always" },
  { value: "some" as const, label: "Sometimes" },
  { value: "never" as const, label: "Never" },
];
const HABITS: { key: "links" | "asks" | "exclaims" | "dashes"; label: string; hint?: ReactNode }[] = [
  { key: "links", label: "Begin a sentence with And, But or So" },
  { key: "asks", label: "Ask the reader a question now and then" },
  { key: "exclaims", label: "Use exclamation marks" },
  {
    key: "dashes",
    label: "Use dashes",
    hint: "Many readers take a dash for the sign of a machine, so this is only for people who use them.",
  },
];
const MOST_FAVOURITES = 5;

/** What the rules counted in their texts, with a way to put each of it right. */
export function Findings({
  found,
  choices,
  onChoose,
}: {
  found: Manner;
  choices: WritingChoices;
  onChoose: (choices: WritingChoices) => void;
}) {
  const id = useId();
  const { says } = choices;
  const now = { found, choices };
  return (
    <section aria-labelledby={`${id}-title`} className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="min-w-0 flex-1 basis-60 space-y-1">
          <h3 id={`${id}-title`} className="font-semibold leading-snug text-fg">
            What we noticed
          </h3>
          <p className="text-sm text-fg-muted">
            From {found.sentences} sentences of yours. Put right what doesn&apos;t sound like you.
          </p>
        </div>
        {hasCorrections(choices) ? (
          <Button size="sm" variant="ghost" onClick={() => onChoose({ ...choices, says: {} })}>
            <RotateCcw aria-hidden="true" />
            Back to what we found
          </Button>
        ) : null}
      </div>
      <div className="space-y-4 rounded-lg p-4 ring-1 ring-line">
        <ChoiceRow
          name="length"
          label="Your sentences"
          hint={`Half of them have ${found.usual} words or fewer.`}
          options={LENGTHS}
          value={holds(found, says, "length")!}
          onChange={(value) => onChoose(correct(now, "length", value))}
        />
        <ChoiceRow
          name="contracts"
          label="Short forms, such as I'm and don't"
          hint={found.contracts ? undefined : "There was no place for one in your texts."}
          options={SHORT_FORMS}
          value={holds(found, says, "contracts") ?? "always"}
          onChange={(value) => onChoose(correct(now, "contracts", value))}
        />
        {HABITS.map(({ key, label, hint }) => (
          <Switch
            key={key}
            label={label}
            hint={hint}
            checked={Boolean(holds(found, says, key))}
            onChange={(event) => onChoose(correct(now, key, event.target.checked))}
          />
        ))}
        <div className="space-y-1.5">
          <label htmlFor={`${id}-words`} className="block text-sm font-medium text-fg">
            Small words you like
          </label>
          <TagInput
            id={`${id}-words`}
            value={says.favourites ?? found.favourites}
            onChange={(favourites) => onChoose({ ...choices, says: { ...says, favourites } })}
            placeholder="quite, actually"
            max={MOST_FAVOURITES}
            maxLength={40}
            itemLabel="word"
            describedBy={`${id}-words-hint`}
          />
          <p id={`${id}-words-hint`} className="text-xs text-fg-muted">
            They come up more often in your texts than in most. A letter gets one or two of them, where they fit.
          </p>
        </div>
      </div>
    </section>
  );
}
