"use client";

import { LoaderCircle } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { FieldError, Textarea } from "@/components/ui/field";
import { countOf } from "@/lib/agent";
import { messageOf } from "@/lib/api/errors";
import { countWords } from "@/lib/letters";

const LONGEST = 8000;

/** The whole letter in one box, for people who'd rather type. */
export function LetterEditor({
  text = "",
  button,
  hint,
  pending,
  error,
  onSave,
  onCancel,
}: {
  text?: string;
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
        aria-label="Cover letter"
        autoFocus
        value={draft}
        maxLength={LONGEST}
        placeholder={"Dear Tulva team,\n\nPaste or type your letter here."}
        onChange={(event) => setDraft(event.target.value)}
        className="min-h-80 px-5! py-5! text-[0.9375rem]! leading-[1.75]! field-sizing-content"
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
        <p className="ml-auto text-xs tabular-nums text-fg-muted">{countOf(countWords(draft), "word")}</p>
      </div>
      <FieldError>{messageOf(error)}</FieldError>
    </form>
  );
}
