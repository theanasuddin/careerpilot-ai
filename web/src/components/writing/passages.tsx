"use client";

import { Check } from "lucide-react";
import { useId } from "react";

import type { WritingChoices, WritingPage } from "@/lib/api/client";
import { cn } from "@/lib/cn";

const MOST = 2;

/** Out of everything they gave us, this is what a model reads. */
export function Passages({
  page: { passages },
  choices,
  onChoose,
}: {
  page: WritingPage;
  choices: WritingChoices;
  onChoose: (choices: WritingChoices) => void;
}) {
  const id = useId();
  const texts = passages.map(({ text }) => text);
  const picked = texts.filter((text) => choices.passages?.includes(text));
  // Without a choice of theirs, it's the ones that show best how they write.
  const used = picked.length ? picked : texts.slice(0, MOST);
  if (!passages.length) return null;

  function toggle(text: string) {
    const next = used.includes(text) ? used.filter((each) => each !== text) : [...used, text];
    onChoose({ ...choices, passages: texts.filter((each) => next.includes(each)) });
  }

  return (
    <section aria-labelledby={`${id}-title`} className="space-y-4">
      <div className="space-y-1">
        <h3 id={`${id}-title`} className="font-semibold leading-snug text-fg">
          What a model gets to read
        </h3>
        <p className="text-sm text-fg-muted">
          One or two passages, so it can hear you, and nothing else of your texts. What&apos;s in them stays out of your
          letters: the checks see to that.
        </p>
      </div>
      <ul className="space-y-3">
        {passages.map(({ text }) => {
          const checked = used.includes(text);
          // One has to stay, and there's room for two.
          const fixed = checked ? used.length === 1 : used.length >= MOST;
          return (
            <li key={text}>
              <label
                className={cn(
                  "flex gap-3 rounded-lg p-4 ring-1 transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-hue",
                  checked ? "bg-hue/5 ring-hue/60" : "bg-surface ring-line",
                  fixed ? null : "cursor-pointer",
                  !fixed && !checked && "hover:ring-field",
                )}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  aria-disabled={fixed || undefined}
                  onChange={() => {
                    if (!fixed) toggle(text);
                  }}
                  className="sr-only"
                />
                <span
                  aria-hidden="true"
                  className={cn(
                    "mt-1 grid size-4 shrink-0 place-items-center rounded ring-1 ring-inset",
                    checked ? "bg-accent-fill text-white ring-accent-fill" : "ring-field",
                  )}
                >
                  {checked ? <Check className="size-3" strokeWidth={3} /> : null}
                </span>
                <span
                  className={cn(
                    "min-w-0 text-sm leading-relaxed [overflow-wrap:anywhere]",
                    checked ? "text-fg" : "text-fg-muted",
                  )}
                >
                  {text}
                </span>
              </label>
            </li>
          );
        })}
      </ul>
      {passages.length > MOST && used.length === MOST ? (
        <p className="text-xs text-fg-muted">Two at most. Untick one to pick another.</p>
      ) : null}
    </section>
  );
}
