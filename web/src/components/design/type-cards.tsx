"use client";

import type { CSSProperties } from "react";

import { Card, CardHeader } from "@/components/ui/card";
import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { Switch } from "@/components/ui/switch";
import type { Design, DesignPage } from "@/lib/api/client";
import {
  COLOURS,
  HEADINGS,
  headingsOf,
  LARGEST,
  MARGINS,
  NAME_PLACES,
  points,
  sizeOf,
  SMALLEST,
  SPACINGS,
} from "@/lib/design";

import { ChoiceRow } from "./choice-row";
import { TypefacePicker } from "./typeface-picker";

export type Set = <Key extends keyof Design>(key: Key, value: Design[Key]) => void;

/** Everything about how it looks that a style brings along and someone may want otherwise. */
export function TypeCards({ page, design, set }: { page: DesignPage; design: Design; set: Set }) {
  const hasSmallCaps = page.typefaces[design.typeface].small_caps;
  return (
    <>
      <Card aria-labelledby="typeface-title">
        <CardHeader
          id="typeface-title"
          title="Typeface and colour"
          description="They all come with LaTeX, and an employer's system can read the text in every one of them."
        />
        <div className="@container space-y-5">
          <TypefacePicker value={design.typeface} onChange={(value) => set("typeface", value)} />
          <SizeSlider page={page} design={design} set={set} />
          <SingleChoiceChips
            name="colour"
            legend="Colour of headings, lines and dots"
            options={COLOURS.map((option) => ({
              ...option,
              icon: (
                <span
                  aria-hidden="true"
                  className="size-3 rounded-full ring-1 ring-field"
                  style={{ background: `#${page.colours[option.value]}` }}
                />
              ),
            }))}
            value={design.colour}
            onChange={(value) => value && set("colour", value)}
          />
        </div>
      </Card>
      <Card aria-labelledby="space-title">
        <CardHeader id="space-title" title="Headings and space" />
        <div className="space-y-5">
          <ChoiceRow
            name="headings"
            label="Headings"
            hint={hasSmallCaps ? undefined : "This typeface has no small capitals."}
            options={HEADINGS.filter(({ value }) => hasSmallCaps || value !== "small_caps")}
            value={headingsOf(page, design)}
            onChange={(value) => set("headings", value)}
          />
          <Switch
            label="Lines at the headings"
            checked={design.lines}
            onChange={(event) => set("lines", event.target.checked)}
          />
          <ChoiceRow
            name="name"
            label="Your name"
            options={NAME_PLACES}
            value={design.name}
            onChange={(value) => set("name", value)}
          />
          <ChoiceRow
            name="spacing"
            label="Spacing"
            options={SPACINGS}
            value={design.spacing}
            onChange={(value) => set("spacing", value)}
          />
          <ChoiceRow
            name="margins"
            label="Margins"
            options={MARGINS}
            value={design.margins}
            onChange={(value) => set("margins", value)}
          />
          <Switch
            label="Straight right edge"
            hint={`Every line is as long as the others, as in a book.${page.language === "en" ? "" : " Long words can leave gaps then."}`}
            checked={design.justified}
            onChange={(event) => set("justified", event.target.checked)}
          />
        </div>
      </Card>
    </>
  );
}

function SizeSlider({ page, design, set }: { page: DesignPage; design: Design; set: Set }) {
  const size = points(sizeOf(page, design));
  return (
    <div className="space-y-1">
      <div className="flex items-baseline justify-between gap-4 text-sm">
        <label htmlFor="text-size" className="font-medium text-fg">
          Text size
        </label>
        <span className="tabular-nums text-fg-muted">{size}</span>
      </div>
      <input
        id="text-size"
        type="range"
        min={SMALLEST}
        max={LARGEST}
        value={design.size}
        aria-valuetext={size}
        onChange={(event) => set("size", event.target.valueAsNumber)}
        className="slider w-full"
        style={{ "--filled": (design.size - SMALLEST) / (LARGEST - SMALLEST) } as CSSProperties}
      />
    </div>
  );
}
