"use client";

import { FileUp, LoaderCircle } from "lucide-react";
import { useId, useRef, useState, type DragEvent, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field, FieldError, Textarea } from "@/components/ui/field";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { countOf } from "@/lib/agent";
import { messageOf } from "@/lib/api/errors";
import { useAddSample } from "@/lib/api/writing";
import { cn } from "@/lib/cn";
import { MAX_FILE_BYTES } from "@/lib/documents";
import { countWords } from "@/lib/letters";

/** Longer than this and the API cuts it anyway. */
const MOST_CHARS = 60_000;

/** A place for something they wrote: pasted, chosen or dropped. */
export function SampleBox({ onAdded, onCancel }: { onAdded: () => void; onCancel?: () => void }) {
  const id = useId();
  const add = useAddSample();
  const file = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [over, setOver] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  useOnLeave(() => {
    add.reset();
    setProblem(null);
  });

  function send(sample: string | File) {
    setProblem(null);
    add.mutate(sample, {
      onSuccess: () => {
        setText("");
        onAdded();
      },
    });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!add.isPending && text.trim()) send(text);
  }

  function take(chosen: File | undefined) {
    if (!chosen || add.isPending) return;
    add.reset();
    if (chosen.size > MAX_FILE_BYTES) setProblem("This file is over 4 MB. Paste the text instead.");
    else send(chosen);
  }

  function onDrop(event: DragEvent) {
    if (!event.dataTransfer.files.length) return;
    event.preventDefault();
    setOver(false);
    take(event.dataTransfer.files[0]);
  }

  return (
    <form
      onSubmit={submit}
      onDragOver={(event) => {
        // Text that's dragged goes into the field by itself.
        if (!event.dataTransfer.types.includes("Files")) return;
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
      }}
      onDrop={onDrop}
      className={cn("space-y-3 rounded-lg border border-dashed p-4 transition-colors", over ? "border-hue bg-hue/5" : "border-field")}
    >
      <Field
        id={`${id}-text`}
        label="Something you wrote"
        hint="Paste it the way it was, without tidying it up. We take out phone numbers, addresses and links."
      >
        <Textarea
          id={`${id}-text`}
          aria-describedby={`${id}-text-hint`}
          value={text}
          maxLength={MOST_CHARS}
          onChange={(event) => setText(event.target.value)}
          className="max-h-96 min-h-28! field-sizing-content"
        />
      </Field>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" size="sm" disabled={add.isPending || !text.trim()}>
          {add.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Add this text
        </Button>
        <Button size="sm" variant="secondary" disabled={add.isPending} onClick={() => file.current?.click()}>
          <FileUp aria-hidden="true" />
          Choose a file
        </Button>
        {onCancel ? (
          <Button size="sm" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        ) : null}
        <span className="text-xs text-fg-muted">
          {text.trim() ? (
            countOf(countWords(text), "word")
          ) : (
            <>
              PDF, Word or a text file.<span className="pointer-coarse:hidden"> You can drop it here, too.</span>
            </>
          )}
        </span>
      </div>
      <input
        ref={file}
        type="file"
        accept=".pdf,.docx,.txt,.md,.eml,.html,.htm"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(event) => {
          take(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      <FieldError>{problem ?? messageOf(add.error)}</FieldError>
    </form>
  );
}
