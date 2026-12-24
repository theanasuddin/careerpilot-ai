"use client";

import { Check } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

type Option<T extends string> = { value: T; label: string; icon?: ReactNode };

const chipClasses =
  "inline-flex cursor-pointer select-none items-center gap-1.5 rounded-full px-3 py-1.5 text-sm ring-1 ring-inset transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-hue";

/** Pick any number of options. Each chip is a real checkbox, so keyboards work. */
export function MultiChoiceChips<T extends string>({
  name,
  legend,
  options,
  value,
  onChange,
}: {
  name: string;
  legend: string;
  options: Option<T>[];
  value: T[];
  onChange: (next: T[]) => void;
}) {
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium text-fg">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((option) => {
          const checked = value.includes(option.value);
          return (
            <label
              key={option.value}
              className={cn(
                chipClasses,
                checked
                  ? "bg-hue/10 text-fg ring-hue/60"
                  : "bg-surface text-fg-muted ring-line hover:text-fg hover:ring-field",
              )}
            >
              <input
                type="checkbox"
                name={name}
                value={option.value}
                checked={checked}
                onChange={(event) =>
                  onChange(
                    event.target.checked
                      ? options.map((o) => o.value).filter((v) => v === option.value || value.includes(v))
                      : value.filter((v) => v !== option.value),
                  )
                }
                className="sr-only"
              />
              {checked ? <Check className="size-3.5 text-accent-text" aria-hidden="true" /> : null}
              {option.label}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

/** Pick one option. With `noneLabel`, there is also a choice for none. Uses radio buttons. */
export function SingleChoiceChips<T extends string>({
  name,
  legend,
  options,
  value,
  onChange,
  noneLabel,
}: {
  name: string;
  legend: string;
  options: Option<T>[];
  value: T | null;
  onChange: (next: T | null) => void;
  noneLabel?: string;
}) {
  const all: { value: T | null; label: string; icon?: ReactNode }[] = noneLabel
    ? [{ value: null, label: noneLabel }, ...options]
    : options;
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium text-fg">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {all.map((option) => {
          const checked = option.value === value;
          return (
            <label
              key={option.value ?? "none"}
              className={cn(
                chipClasses,
                checked
                  ? "bg-hue/10 text-fg ring-hue/60"
                  : "bg-surface text-fg-muted ring-line hover:text-fg hover:ring-field",
              )}
            >
              <input
                type="radio"
                name={name}
                value={option.value ?? ""}
                checked={checked}
                onChange={() => onChange(option.value)}
                className="sr-only"
              />
              {option.icon}
              {option.label}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
