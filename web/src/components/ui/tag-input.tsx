"use client";

import { X } from "lucide-react";
import { useId, useRef, useState, type KeyboardEvent } from "react";

import { cn } from "@/lib/cn";

import { inputClasses } from "./field";

/**
 * A list of short values typed one at a time. Enter or a comma adds the value, Backspace
 * in the empty box removes the last one, and pasting "a, b, c" adds all three.
 */
export function TagInput({
  id,
  value,
  onChange,
  placeholder,
  max,
  maxLength = 80,
  invalid,
  describedBy,
  itemLabel,
}: {
  id: string;
  value: string[];
  onChange: (next: string[]) => void;
  placeholder?: string;
  max: number;
  maxLength?: number;
  invalid?: boolean;
  describedBy?: string;
  /** Used in the remove button's label, for example "job title". */
  itemLabel: string;
}) {
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const noticeId = useId();
  const full = value.length >= max;

  function add(raw: string) {
    const parts = raw
      .split(",")
      .map((part) => part.trim().slice(0, maxLength))
      .filter(Boolean);
    if (!parts.length) return;

    const next = [...value];
    let skipped = 0;
    for (const part of parts) {
      const duplicate = next.some((item) => item.toLocaleLowerCase() === part.toLocaleLowerCase());
      if (duplicate) continue;
      if (next.length >= max) {
        skipped += 1;
        continue;
      }
      next.push(part);
    }
    onChange(next);
    setDraft("");
    setNotice(skipped ? `You can add up to ${max}. ${skipped} not added.` : null);
  }

  function remove(index: number) {
    onChange(value.filter((_, i) => i !== index));
    setNotice(null);
    inputRef.current?.focus();
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" || event.key === ",") {
      event.preventDefault();
      add(draft);
    } else if (event.key === "Backspace" && draft === "" && value.length > 0) {
      event.preventDefault();
      remove(value.length - 1);
    }
  }

  return (
    <div>
      <div
        className={cn(
          inputClasses,
          "flex min-h-10 cursor-text flex-wrap items-center gap-1.5 py-1.5 focus-within:border-hue focus-within:ring-2 focus-within:ring-hue/30",
          invalid && "border-accent-text",
        )}
        onClick={() => inputRef.current?.focus()}
      >
        {value.map((item, index) => (
          <span
            key={`${item}-${index}`}
            className="inline-flex max-w-full items-center gap-1 rounded-md bg-line/60 py-0.5 pl-2 pr-1 text-sm text-fg"
          >
            <span className="min-w-0 [overflow-wrap:anywhere]">{item}</span>
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                remove(index);
              }}
              className="grid size-5 shrink-0 place-items-center rounded text-fg-muted hover:bg-accent-fill hover:text-white"
              aria-label={`Remove ${itemLabel} ${item}`}
            >
              <X className="size-3" aria-hidden="true" />
            </button>
          </span>
        ))}
        <input
          ref={inputRef}
          id={id}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
          onBlur={() => add(draft)}
          onPaste={(event) => {
            const text = event.clipboardData.getData("text");
            if (text.includes(",")) {
              event.preventDefault();
              add(text);
            }
          }}
          placeholder={full ? undefined : value.length ? `Add another ${itemLabel}` : placeholder}
          disabled={full}
          maxLength={maxLength}
          aria-invalid={invalid || undefined}
          aria-describedby={[describedBy, notice ? noticeId : null].filter(Boolean).join(" ") || undefined}
          className="min-w-32 flex-1 bg-transparent py-0.5 text-sm text-fg outline-none placeholder:text-fg-muted disabled:cursor-not-allowed"
        />
      </div>
      <p id={noticeId} className="mt-1 text-xs text-fg-muted" aria-live="polite">
        {notice}
      </p>
    </div>
  );
}
