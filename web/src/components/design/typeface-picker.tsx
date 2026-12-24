"use client";

import type { Design } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { TYPEFACES } from "@/lib/design";

/** Every typeface, its name set in itself. */
export function TypefacePicker({
  value,
  onChange,
}: {
  value: Design["typeface"];
  onChange: (next: Design["typeface"]) => void;
}) {
  return TYPEFACES.map(({ legend, options }) => (
    <fieldset key={legend}>
      <legend className="mb-2 text-xs text-fg-muted">{legend}</legend>
      <div className="grid grid-cols-2 gap-2 @md:grid-cols-3">
        {options.map((option) => {
          const checked = option.value === value;
          return (
            <label
              key={option.value}
              className={cn(
                "relative flex cursor-pointer items-center overflow-hidden rounded-md px-3 py-2 ring-1 ring-inset transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-hue",
                checked ? "bg-hue/10 text-fg ring-hue/60" : "text-fg-muted ring-line hover:text-fg hover:ring-field",
              )}
            >
              <input
                type="radio"
                name="typeface"
                value={option.value}
                checked={checked}
                onChange={() => onChange(option.value)}
                className="sr-only"
              />
              <span className="sr-only">{option.label}</span>
              {/* Made by the API's design_pictures.py. Every name has the same box around it, so
                  they all get smaller together on a small screen. */}
              <svg viewBox="0 0 130 24" className="w-full max-w-[8.125rem] fill-current" aria-hidden="true">
                <use href={`/design/typefaces.svg#${option.value}`} />
              </svg>
            </label>
          );
        })}
      </div>
    </fieldset>
  ));
}
