"use client";

import { useId } from "react";

import { ChoiceRow } from "@/components/design/choice-row";
import { Card, CardHeader } from "@/components/ui/card";
import { Select } from "@/components/ui/field";
import { TagInput } from "@/components/ui/tag-input";
import type { WritingChoices } from "@/lib/api/client";

const SPELLINGS = [
  { value: "ad" as const, label: "Like the ad" },
  { value: "british" as const, label: "British" },
  { value: "american" as const, label: "American" },
];
const GREETINGS = [
  { value: "tone" as const, label: "By tone" },
  { value: "Dear" as const, label: "Dear" },
  { value: "Hello" as const, label: "Hello" },
  { value: "Hi" as const, label: "Hi" },
];
type Goodbye = NonNullable<WritingChoices["goodbye"]>;
const GOODBYES: Goodbye[] = ["Kind regards", "Best regards", "Warm regards", "Best wishes", "Yours sincerely", "Best"];
const MOST_AVOIDED = 20;

/** What holds whatever tone a letter has. */
export function InEveryTone({
  choices,
  onChoose,
}: {
  choices: WritingChoices;
  onChoose: (choices: WritingChoices) => void;
}) {
  const id = useId();
  return (
    <Card aria-labelledby={`${id}-title`}>
      <CardHeader id={`${id}-title`} title="In every tone" description="These hold for all your letters and answers." />
      <div className="space-y-5">
        <div className="space-y-1.5">
          <label htmlFor={`${id}-never`} className="block text-sm font-medium text-fg">
            Words you never use
          </label>
          <TagInput
            id={`${id}-never`}
            value={choices.avoided}
            onChange={(avoided) => onChoose({ ...choices, avoided })}
            placeholder="synergy, rockstar"
            max={MOST_AVOIDED}
            maxLength={40}
            itemLabel="word"
            describedBy={`${id}-never-hint`}
          />
          <p id={`${id}-never-hint`} className="text-xs text-fg-muted">
            Drafts go without them, and if one slips in, the checks point at it. Press Enter after each.
          </p>
        </div>
        <ChoiceRow
          name="spelling"
          label="Spelling"
          hint="Colour and organise are British, color and organize American."
          options={SPELLINGS}
          value={choices.spelling}
          onChange={(spelling) => onChoose({ ...choices, spelling })}
        />
        <ChoiceRow
          name="greeting"
          label="Letters begin with"
          options={GREETINGS}
          value={choices.greeting ?? "tone"}
          onChange={(greeting) => onChoose({ ...choices, greeting: greeting === "tone" ? null : greeting })}
        />
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
          <label htmlFor={`${id}-goodbye`} className="min-w-0 flex-1 basis-40 text-sm font-medium text-fg">
            Letters end with
          </label>
          <Select
            id={`${id}-goodbye`}
            value={choices.goodbye ?? ""}
            onChange={(event) => onChoose({ ...choices, goodbye: (event.target.value || null) as Goodbye | null })}
            className="w-auto!"
          >
            <option value="">By tone</option>
            {GOODBYES.map((goodbye) => (
              <option key={goodbye} value={goodbye}>
                {goodbye}
              </option>
            ))}
          </Select>
        </div>
      </div>
    </Card>
  );
}
