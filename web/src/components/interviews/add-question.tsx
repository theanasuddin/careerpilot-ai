"use client";

import { LoaderCircle, Plus } from "lucide-react";
import { useId, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useAddInterviewQuestion } from "@/lib/api/interviews";
import type { InterviewQuestionInput } from "@/lib/api/client";

/** One line for a question. After each one the cursor stays, so that the next can follow. */
export function AddQuestion({
  applicationId,
  label,
  like,
  what,
}: {
  applicationId: string;
  label: string;
  /** An example. */
  like: string;
  /** For them, or one that was really asked. */
  what?: Partial<Pick<InterviewQuestionInput, "for_them" | "asked">>;
}) {
  const id = useId();
  const field = useRef<HTMLInputElement>(null);
  const [question, setQuestion] = useState("");
  const add = useAddInterviewQuestion(applicationId);
  const words = question.trim();

  function submit(event: FormEvent) {
    event.preventDefault();
    if (words.length < 2 || add.isPending) return;
    add.mutate(
      { question: words, for_them: false, asked: false, ...what },
      {
        onSuccess: () => {
          setQuestion("");
          field.current?.focus();
        },
      },
    );
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      <Field id={id} label={label}>
        <div className="flex gap-2">
          <Input
            ref={field}
            id={id}
            value={question}
            maxLength={500}
            autoComplete="off"
            placeholder={like}
            onChange={(event) => setQuestion(event.target.value)}
          />
          <Button type="submit" variant="secondary" disabled={words.length < 2 || add.isPending}>
            {add.isPending ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : (
              <Plus aria-hidden="true" />
            )}
            Add
          </Button>
        </div>
      </Field>
      <Problem error={add.error} />
    </form>
  );
}
