"use client";

import { Plus } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import type { ApplicationDetail, WrittenText, WrittenTexts } from "@/lib/api/client";
import { useTexts, useWriteAnswer } from "@/lib/api/texts";

import { AnswerStart } from "./answer-start";
import { BeingWritten, WritingProblem } from "./being-written";
import { QuestionForm } from "./question-form";
import { TextView } from "./text-view";

function Answer({ applicationId, text, texts }: { applicationId: string; text: WrittenText; texts: WrittenTexts }) {
  const titleId = useId();
  const write = useWriteAnswer(applicationId);
  const [again, setAgain] = useState(false);
  const title = (
    <h3 id={titleId} className="font-medium leading-snug text-fg [overflow-wrap:anywhere]">
      {text.question}
    </h3>
  );
  const start = (
    <AnswerStart
      // A question back, or an answer they switched to, brings its own words along.
      key={`${text.asks}-${text.updated_at}`}
      applicationId={applicationId}
      text={text}
      texts={texts}
      write={write}
      onStarted={() => setAgain(false)}
      onCancel={text.body ? () => setAgain(false) : undefined}
    />
  );
  const problem = (
    <WritingProblem
      text={text}
      pending={write.isPending}
      onRetry={() => write.mutate({ id: text.id, own_words: write.variables?.own_words ?? text.own_words })}
    />
  );

  return (
    <li aria-labelledby={titleId} className="space-y-4 py-6 first:pt-0">
      {text.status === "writing" ? (
        <BeingWritten text={text} title={title} />
      ) : text.body ? (
        <>
          <TextView
            applicationId={applicationId}
            text={text}
            title={title}
            onNew={text.only_you ? undefined : () => setAgain(true)}
          />
          {problem}
          {again || text.asks ? <div className="rounded-lg p-4 ring-1 ring-line">{start}</div> : null}
        </>
      ) : (
        <>
          {title}
          {problem}
          {start}
        </>
      )}
    </li>
  );
}

function Answers({ application, texts }: { application: ApplicationDetail; texts: WrittenTexts }) {
  const write = useWriteAnswer(application.id);
  // Once it's sent, there's rarely another question to answer.
  const sent = application.stage !== "saved";
  const [adding, setAdding] = useState(false);
  const { answers } = texts;
  return (
    <>
      {answers.length ? (
        <ul className="mb-6 divide-y divide-line border-b border-line">
          {answers.map((text) => (
            <Answer key={text.id} applicationId={application.id} text={text} texts={texts} />
          ))}
        </ul>
      ) : null}
      {sent && !adding ? (
        <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>
          <Plus aria-hidden="true" />
          Add a question
        </Button>
      ) : (
        <QuestionForm
          applicationId={application.id}
          texts={texts}
          write={write}
          onCancel={sent ? () => setAdding(false) : undefined}
        />
      )}
    </>
  );
}

/** Questions from the application form, each with an answer that fits its box. */
export function AnswersCard({ application }: { application: ApplicationDetail }) {
  const titleId = useId();
  // The letter's card says so when they can't be loaded.
  const { data: texts } = useTexts(application.id);
  if (!texts) return null;
  return (
    <Card id="answers" aria-labelledby={titleId} className="scroll-mt-24">
      <CardHeader
        id={titleId}
        title="Questions in the form"
        description="Many forms ask for more than a letter. Paste a question, and copy the answer back once you like it."
      />
      <Answers application={application} texts={texts} />
    </Card>
  );
}
