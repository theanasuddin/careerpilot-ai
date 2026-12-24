"use client";

import { ArrowDown, ArrowUp } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { Switch } from "@/components/ui/switch";
import type { CvPart, Design, DesignPage } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import {
  inPages,
  LANGUAGES,
  movePart,
  PAGE_COUNTS,
  PAPERS,
  PART_NAMES,
  partsOf,
  skillCounts,
} from "@/lib/design";

import { ChoiceRow } from "./choice-row";
import { LettersCard } from "./letters-card";
import type { Set } from "./type-cards";

/** What's about someone's CV, letters and paper, whatever the style. */
export function PageCards({
  page,
  design,
  set,
  tooLong,
}: {
  page: DesignPage;
  design: Design;
  set: Set;
  /** It takes more pages than they want. */
  tooLong: boolean;
}) {
  const counts = skillCounts(page.skills);
  return (
    <>
      {/* On phones the preview covers the upper half. */}
      <Card id="cv" aria-labelledby="cv-title" className="scroll-mt-24 max-lg:scroll-mt-[calc(40dvh+9.5rem)]">
        <CardHeader id="cv-title" title="Your CV" />
        <div className="space-y-5">
          <ChoiceRow
            name="pages"
            label="How many pages"
            hint={
              tooLong && design.pages ? (
                <CheckNote>
                  It&apos;s too long for {inPages(design.pages)}, even in the smallest type that&apos;s easy to
                  read. Leave out what you can spare.
                </CheckNote>
              ) : (
                "Pick a limit, and smaller type and less space make it fit."
              )
            }
            options={PAGE_COUNTS}
            value={design.pages ? `${design.pages}` : "any"}
            onChange={(value) => set("pages", value === "any" ? null : Number(value))}
          />
          {counts.length > 1 ? (
            <ChoiceRow
              name="most_skills"
              label="How many skills"
              hint={`You have ${page.skills}.${page.skills > 30 ? " We suggest 30 at most." : ""} The ones a job asks for stay first, then the ones your work shows most.`}
              options={counts}
              value={counts.find(({ value }) => value === `${design.most_skills}`)?.value ?? "all"}
              onChange={(value) => set("most_skills", value === "all" ? null : Number(value))}
            />
          ) : null}
          <Switch
            label="Sort the skills by kind"
            hint="A line for programming, one for databases and so on, with your languages below. Otherwise they're all in one list."
            checked={design.skills_by_kind}
            onChange={(event) => set("skills_by_kind", event.target.checked)}
          />
          <ChoiceRow
            name="language"
            label="Headings in"
            hint="The language of your profile, unless you pick another. Dates and the names of languages go with it."
            options={LANGUAGES}
            value={design.language ?? page.language}
            onChange={(value) => set("language", value === page.language ? null : value)}
          />
          <PartOrder page={page} design={design} onChange={(order) => set("order", order)} />
        </div>
      </Card>
      <LettersCard page={page} design={design} set={set} />
      <Card aria-labelledby="paper-title">
        <CardHeader id="paper-title" title="Paper" />
        <ChoiceRow
          name="paper"
          label="Size"
          hint="A4 everywhere but in North America."
          options={PAPERS}
          value={design.paper}
          onChange={(value) => set("paper", value)}
        />
      </Card>
    </>
  );
}

function PartOrder({
  page,
  design,
  onChange,
}: {
  page: DesignPage;
  design: Design;
  onChange: (order: CvPart[] | null) => void;
}) {
  const id = useId();
  const [said, setSaid] = useState("");
  const parts = partsOf(page, design);

  function move(part: CvPart, by: -1 | 1) {
    const place = parts.indexOf(part) + by;
    if (!parts[place]) return;
    onChange(movePart(page, design, part, by));
    setSaid(`${PART_NAMES[part]} is number ${place + 1} of ${parts.length} now.`);
  }

  return (
    <div className="space-y-2">
      <div className="flex min-h-8 items-center justify-between gap-4">
        <p id={id} className="text-sm font-medium text-fg">
          What comes first
        </p>
        {design.order ? (
          <Button size="sm" variant="ghost" onClick={() => onChange(null)}>
            Usual order
          </Button>
        ) : null}
      </div>
      <ol aria-labelledby={id} className="divide-y divide-line rounded-lg ring-1 ring-line">
        {parts.map((part, index) => (
          <li key={part} className="flex items-center justify-between gap-4 py-1 pl-3 pr-1.5 text-sm text-fg">
            {PART_NAMES[part]}
            <span className="flex">
              <MoveButton part={part} by={-1} end={index === 0} onMove={move} />
              <MoveButton part={part} by={1} end={index === parts.length - 1} onMove={move} />
            </span>
          </li>
        ))}
      </ol>
      <p role="status" className="sr-only">
        {said}
      </p>
    </div>
  );
}

function MoveButton({
  part,
  by,
  end,
  onMove,
}: {
  part: CvPart;
  by: -1 | 1;
  /** It can't go any further. A button that's switched off would lose the focus. */
  end: boolean;
  onMove: (part: CvPart, by: -1 | 1) => void;
}) {
  const Icon = by < 0 ? ArrowUp : ArrowDown;
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={`Move ${PART_NAMES[part]} ${by < 0 ? "up" : "down"}`}
      aria-disabled={end}
      onClick={() => onMove(part, by)}
      className={cn(end && "pointer-events-none opacity-30")}
    >
      <Icon aria-hidden="true" />
    </Button>
  );
}
