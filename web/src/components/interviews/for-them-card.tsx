"use client";

import { X } from "lucide-react";
import { useId } from "react";

import { Card, CardHeader } from "@/components/ui/card";
import { Problem } from "@/components/ui/problem";
import type { InterviewQuestion, Preparation } from "@/lib/api/client";
import { useChangeInterviewQuestion, useRemoveInterviewQuestion } from "@/lib/api/interviews";

import { AddQuestion } from "./add-question";

function Row({ applicationId, question }: { applicationId: string; question: InterviewQuestion }) {
  const id = useId();
  const change = useChangeInterviewQuestion(applicationId, question);
  const remove = useRemoveInterviewQuestion(applicationId);
  const { why } = question;
  return (
    <li className="py-3">
      <div className="flex items-start gap-3">
        <input
          id={id}
          type="checkbox"
          checked={question.chosen}
          onChange={(event) => change.mutate({ chosen: event.target.checked })}
          className="mt-0.5 size-4 shrink-0 accent-accent-fill"
        />
        <div className="min-w-0 flex-1 space-y-0.5 [overflow-wrap:anywhere]">
          <label htmlFor={id} className="block cursor-pointer text-sm font-medium leading-snug text-fg">
            {question.question}
          </label>
          {why ? (
            <p className="text-xs leading-relaxed text-fg-muted">
              {why.where ? (
                <>
                  {why.where}: &ldquo;{why.text}&rdquo;
                </>
              ) : (
                why.text
              )}
            </p>
          ) : null}
        </div>
        {why ? null : (
          <button
            type="button"
            onClick={() => remove.mutate(question.id)}
            className="grid size-7 shrink-0 place-items-center rounded-md text-fg-muted hover:bg-line/60 hover:text-fg"
          >
            <X className="size-4" aria-hidden="true" />
            <span className="sr-only">Remove {question.question}</span>
          </button>
        )}
      </div>
      <Problem error={change.error ?? remove.error} />
    </li>
  );
}

/** What to ask them. Every interview ends with it, and those who ask nothing look bored. */
export function ForThemCard({ applicationId, preparation }: { applicationId: string; preparation: Preparation }) {
  const titleId = useId();
  const { for_them: questions, status } = preparation;
  if (status === "writing" || (status === "none" && !questions.length)) return null;
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="What to ask them"
        description="Most interviews end with your questions. Two or three are enough, and the ticked ones are on your page for the day."
      />
      <ul className="mb-5 divide-y divide-line border-y border-line">
        {questions.map((question) => (
          <Row key={question.id} applicationId={applicationId} question={question} />
        ))}
      </ul>
      <AddQuestion
        applicationId={applicationId}
        label="Add your own"
        like="How do you decide what to build next?"
        what={{ for_them: true }}
      />
    </Card>
  );
}
