"use client";

import { LoaderCircle } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { countOf } from "@/lib/agent";
import type { WrittenText } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { charsLabel, countChars, countWords } from "@/lib/letters";

const LONGEST = 8000;

/** The whole letter or answer in one box, for people who'd rather type. */
export function TextEditor({
  kind,
  text = "",
  language,
  maxChars = null,
  button,
  hint,
  pending,
  error,
  onSave,
  onCancel,
}: {
  kind: WrittenText["kind"];
  text?: string;
  /** What it's in, for the browser's spell checker. */
  language?: string;
  /** What the form has room for. */
  maxChars?: number | null;
  button: string;
  hint?: string;
  pending: boolean;
  error: unknown;
  onSave: (text: string) => void;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState(text);
  useUnsavedWarning(draft !== text);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (draft.trim() && !pending) onSave(draft);
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <Textarea
        aria-label={kind === "letter" ? "Cover letter" : "Your answer"}
        lang={language}
        autoFocus
        value={draft}
        maxLength={LONGEST}
        placeholder={kind === "letter" ? "Dear Tulva team,\n\nPaste or type your letter here." : "Type or paste your answer here."}
        onChange={(event) => setDraft(event.target.value)}
        className={cn(
          "text-[0.9375rem]! leading-[1.75]! field-sizing-content",
          kind === "letter" ? "min-h-80 px-5! py-5!" : "min-h-28 px-4! py-3! sm:px-5! sm:py-4!",
        )}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" size="sm" disabled={!draft.trim() || pending}>
          {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {button}
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        {hint ? <p className="text-xs text-fg-muted">{hint}</p> : null}
        <p className="ml-auto text-xs tabular-nums text-fg-muted">
          {kind === "letter" ? countOf(countWords(draft), "word") : charsLabel(countChars(draft), maxChars)}
        </p>
      </div>
      <Problem error={error} />
    </form>
  );
}
