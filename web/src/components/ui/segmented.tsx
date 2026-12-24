"use client";

import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/** One of a few short options, side by side. They're radio buttons, so the arrow keys work. */
export function Segmented<T extends string>({
  name,
  label,
  labelledBy,
  options,
  value,
  onChange,
}: {
  name: string;
  /** Says what they're about, unless something on the page does. */
  label?: string;
  labelledBy?: string;
  options: { value: T; label: string; icon?: ReactNode }[];
  value: T;
  onChange: (next: T) => void;
}) {
  return (
    <div
      role="radiogroup"
      aria-label={label}
      aria-labelledby={labelledBy}
      className="inline-flex max-w-full flex-wrap rounded-lg bg-fill p-1 ring-1 ring-line"
    >
      {options.map((option) => {
        const checked = option.value === value;
        return (
          <label
            key={option.value}
            className={cn(
              "relative inline-flex cursor-pointer items-center gap-2 whitespace-nowrap rounded-md px-3 py-1.5 text-sm transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-hue [&_svg]:size-4",
              checked
                ? "bg-surface font-medium text-fg ring-1 ring-line [&_svg]:text-accent-text"
                : "text-fg-muted hover:text-fg",
            )}
          >
            <input
              type="radio"
              name={name}
              value={option.value}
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
  );
}
