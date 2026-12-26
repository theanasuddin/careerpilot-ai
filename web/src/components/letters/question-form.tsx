"use client";

import { LoaderCircle, PenLine } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { ModelButton } from "@/components/models/model-button";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { countOf, nextDay, timeLabel } from "@/lib/agent";
import type { WrittenTexts } from "@/lib/api/client";
import { useAddQuestion, type WriteAnswer } from "@/lib/api/texts";

const FEWEST = 20;
const MOST = 10_000;

/** A question from the form. An answer gets written at once, unless it takes the person. */
export function QuestionForm({
  applicationId,
  texts,
  write,
  onCancel,
}: {
  applicationId: string;
  texts: WrittenTexts;
  write: WriteAnswer;
  onCancel?: () => void;
}) {
  const id = useId();
  const add = useAddQuestion(applicationId);
  const [question, setQuestion] = useState("");
  const [room, setRoom] = useState("");
  const { can_write: canWrite, answers_left: left, answers_a_day: aDay } = texts;
  const inDemo = useInDemo();
  const busy = add.isPending || write.isPending;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!question.trim() || busy) return;
    write.reset();
    add.mutate(
      { question: question.trim(), max_chars: room ? Number(room) : null },
      {
        onSuccess: (text) => {
          setQuestion("");
          setRoom("");
          // For some it takes something they know before anyone can write.
          const theirs =
            text.only_you || text.asks || text.earlier || text.body || text.status === "writing";
          if (!theirs && canWrite && left && !inDemo) write.mutate({ id: text.id, own_words: null });
        },
      },
    );
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <Field id={`${id}-question`} label="A question from the form">
        <Textarea
          id={`${id}-question`}
          value={question}
          maxLength={1000}
          required
          placeholder="Tell us about a project you're proud of."
          onChange={(event) => setQuestion(event.target.value)}
          className="min-h-16! field-sizing-content"
        />
      </Field>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <Field id={`${id}-room`} label="Room for the answer, if the form says so">
          <div className="flex items-center gap-2 text-sm text-fg-muted">
            <Input
              id={`${id}-room`}
              type="number"
              inputMode="numeric"
              min={FEWEST}
              max={MOST}
              value={room}
              placeholder="500"
              onChange={(event) => setRoom(event.target.value)}
              className="w-24!"
            />
            characters
          </div>
        </Field>
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <ModelButton kind="writing" />
          {onCancel ? (
            <Button variant="ghost" onClick={onCancel}>
              Cancel
            </Button>
          ) : null}
          <Button type="submit" variant="secondary" disabled={!question.trim() || busy}>
            {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <PenLine aria-hidden="true" />}
            {inDemo ? "Add it" : "Answer it"}
          </Button>
        </div>
      </div>
      <Problem error={add.error ?? write.error} />
      <p className="text-xs leading-relaxed text-fg-muted">
        {inDemo ? (
          <>
            With an account, a model writes it from the question, the ad and your profile. Here you type an answer
            yourself, and see what the checks make of it.
          </>
        ) : left ? (
          <>
            A model writes it from the question, the ad and your profile, and you check it. What only you can know, such
            as your salary request, stays with you. {countOf(left, "answer")} left today.
          </>
        ) : (
          <>
            You&apos;ve had today&apos;s {aDay} answers, so write this one yourself. You get {aDay} more at{" "}
            {timeLabel(nextDay())}.
          </>
        )}
      </p>
    </form>
  );
}
