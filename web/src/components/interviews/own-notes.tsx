"use client";

import { useId, useRef, useState } from "react";

import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { Field, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { InterviewQuestion } from "@/lib/api/client";
import { useChangeInterviewQuestion } from "@/lib/api/interviews";

/** How long after the last key it's saved. */
const PAUSE = 900;
const LONGEST = 4_000;

/** What someone wants to say, which saves itself while they write. What another page has added to
 * it in the meantime comes in, unless they've changed it here. */
export function useOwnNotes(applicationId: string, question: InterviewQuestion) {
  const change = useChangeInterviewQuestion(applicationId, question);
  const [text, setText] = useState(question.notes);
  const [known, setKnown] = useState(question.notes);
  const [saved, flash] = useSavedFlash(2_500);
  const timer = useRef<number | undefined>(undefined);

  if (question.notes !== known) {
    setKnown(question.notes);
    if (text === known) setText(question.notes);
  }

  function save(notes: string) {
    window.clearTimeout(timer.current);
    if (notes.trim() !== question.notes.trim()) change.mutate({ notes }, { onSuccess: flash });
  }

  function write(notes: string) {
    setText(notes);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => save(notes), PAUSE);
  }

  /** Below what's there already. */
  function add(words: string) {
    const notes = [text.trim(), words.trim()].filter(Boolean).join("\n\n").slice(0, LONGEST);
    setText(notes);
    save(notes);
  }

  useOnLeave(() => save(text));
  return { text, write, add, finish: () => save(text), saved, error: change.error };
}

export function OwnNotes({ notes }: { notes: ReturnType<typeof useOwnNotes> }) {
  const id = useId();
  return (
    <div className="space-y-2">
      <Field
        id={id}
        label={
          <>
            Your notes
            <span role="status" className="text-xs font-normal text-fg-muted">
              {notes.saved ? "Saved" : null}
            </span>
          </>
        }
      >
        <Textarea
          id={id}
          rows={2}
          maxLength={LONGEST}
          className="field-sizing-content min-h-16!"
          placeholder="A few words to remember. They'll be on your page for the day."
          value={notes.text}
          onChange={(event) => notes.write(event.target.value)}
          onBlur={notes.finish}
        />
      </Field>
      <Problem error={notes.error} />
    </div>
  );
}
