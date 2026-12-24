"use client";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import type { Design, DesignChoices, DesignPage } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { changedLook, STYLES, withoutChanges } from "@/lib/design";

/** The styles, each with a picture of the same CV. */
export function StylePicker({
  page: { styles },
  choices,
  onChange,
}: {
  page: DesignPage;
  choices: DesignChoices;
  onChange: (next: DesignChoices) => void;
}) {
  const chosen = STYLES.find(({ value }) => value === choices.style) ?? STYLES[0];
  const changed = changedLook(styles, choices);

  return (
    <Card aria-labelledby="style-title">
      <CardHeader id="style-title" title="Style" description={chosen.about} />
      {/* On phones they're in a row to swipe. The column beside the preview is narrow at first. */}
      <div className="@container">
        <div
          role="radiogroup"
          aria-labelledby="style-title"
          className="-mx-5 flex snap-x gap-2 overflow-x-auto px-5 py-1 sm:mx-0 sm:grid sm:grid-cols-3 sm:overflow-visible sm:px-0 @sm:grid-cols-[repeat(5,minmax(0,8rem))]"
        >
          {STYLES.map(({ value, label }) => (
            <StyleCard
              key={value}
              value={value}
              label={label}
              checked={value === choices.style}
              onChoose={() => onChange({ ...choices, style: value })}
            />
          ))}
        </div>
      </div>
      {changed ? (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
          <p className="min-w-0 flex-1 basis-60 text-sm leading-relaxed text-fg-muted">
            You changed {changed}. That stays when you pick another style.
          </p>
          <Button size="sm" variant="secondary" onClick={() => onChange(withoutChanges(choices))}>
            Undo that
          </Button>
        </div>
      ) : null}
    </Card>
  );
}

function StyleCard({
  value,
  label,
  checked,
  onChoose,
}: {
  value: Design["style"];
  label: string;
  checked: boolean;
  onChoose: () => void;
}) {
  return (
    <label
      className={cn(
        "group relative w-28 shrink-0 cursor-pointer snap-start scroll-ml-5 space-y-1.5 rounded-lg p-1.5 ring-1 ring-inset transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-hue sm:w-auto",
        checked ? "bg-hue/10 ring-hue/60" : "ring-line hover:bg-surface hover:ring-field",
      )}
    >
      <input type="radio" name="style" value={value} checked={checked} onChange={onChoose} className="sr-only" />
      {/* The top of the page, where they differ the most. The name below says which one it is. */}
      <span
        aria-hidden="true"
        className="block aspect-[3/4] rounded-sm bg-white bg-[length:100%_auto] bg-top bg-no-repeat shadow-sm"
        style={{ backgroundImage: `url(/design/${value}.png)` }}
      />
      <span className={cn("block text-center text-sm", checked ? "font-medium text-fg" : "text-fg-muted group-hover:text-fg")}>
        {label}
      </span>
    </label>
  );
}
