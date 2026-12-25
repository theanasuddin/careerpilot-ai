"use client";

import { Mic, RotateCw } from "lucide-react";
import { useId } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Problem } from "@/components/ui/problem";
import { PulseDot } from "@/components/ui/pulse-dot";
import { Skeleton } from "@/components/ui/skeleton";
import { timeLabel } from "@/lib/agent";
import type { Preparation } from "@/lib/api/client";
import type { usePrepare } from "@/lib/api/interviews";
import { FOCUS_WORDS, inGroups, practiceHref, readyLabel } from "@/lib/interviews";

import { AddQuestion } from "./add-question";
import { QuestionRow } from "./question-row";

/** Why these are the words of simple rules, and a way to have a model word them. */
function NotWorded({ preparation, onAgain, pending }: { preparation: Preparation; onAgain: () => void; pending: boolean }) {
  const { problem, retry_at: retryAt } = preparation;
  if (!problem || problem === "models_missing") return null;
  const free = retryAt ? new Date(retryAt) : null;
  return (
    <div
      role="status"
      className="mb-5 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-lg bg-surface px-4 py-3 text-sm text-fg ring-1 ring-line"
    >
      <p className="min-w-0 flex-1 basis-60">
        {problem === "models_busy"
          ? `The free models are all busy, so these are the plain questions. ${free && free > new Date() ? `At ${timeLabel(free)} one can word them for this job.` : "One may have time now."}`
          : "Wording them for this job broke off, so these are the plain questions."}
      </p>
      <Button size="sm" variant="secondary" disabled={pending} onClick={onAgain}>
        Try again
      </Button>
    </div>
  );
}

export function QuestionsCard({
  applicationId,
  preparation,
  prepare,
}: {
  applicationId: string;
  preparation: Preparation;
  prepare: ReturnType<typeof usePrepare>;
}) {
  const titleId = useId();
  const { status, questions, focus, made_by: madeBy } = preparation;
  const writing = status === "writing" || prepare.isPending;
  const none = status === "none" && !questions.length;
  const ready = readyLabel(questions);

  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="Likely questions"
        stacks
        description={
          writing
            ? "From the ad and your profile, worded for this job."
            : none
              ? "What the ad and your profile make likely, and what you could say to each."
              : `In an order that fits ${FOCUS_WORDS[focus ?? "first"]}. Open one to see what you could say.`
        }
        action={
          writing || none ? undefined : (
            <ButtonLink href={practiceHref(applicationId)} size="sm">
              <Mic aria-hidden="true" />
              Practise a few
            </ButtonLink>
          )
        }
      />
      {writing ? (
        <div className="space-y-5">
          <p role="status" className="flex items-start gap-2 text-sm text-fg-muted">
            <PulseDot className="relative mt-1.5 size-2" />
            Reading the ad and your profile. It takes a few seconds.
          </p>
          <div className="space-y-4" aria-hidden="true">
            {["w-3/4", "w-2/3", "w-4/5", "w-1/2", "w-3/5"].map((width) => (
              <Skeleton key={width} className={`h-5 ${width}`} />
            ))}
          </div>
        </div>
      ) : (
        <>
          <NotWorded preparation={preparation} pending={prepare.isPending} onAgain={() => prepare.mutate()} />
          {ready ? (
            <p className="-mt-2 mb-4 text-sm font-medium text-success" role="status">
              {ready}
            </p>
          ) : null}
          {status === "none" ? (
            <div className="mb-6">
              <Button onClick={() => prepare.mutate()}>Find the likely questions</Button>
            </div>
          ) : null}
          {inGroups(questions).map(({ title, questions: theirs }) => (
            <section key={title} aria-label={title} className="mb-6">
              <h3 className="border-b border-line pb-2 text-xs font-medium text-fg-muted">{title}</h3>
              <ul className="divide-y divide-line">
                {theirs.map((question) => (
                  <QuestionRow key={question.id} applicationId={applicationId} question={question} />
                ))}
              </ul>
            </section>
          ))}
          <AddQuestion
            applicationId={applicationId}
            label="Add one you expect"
            like="Why did you leave your last job?"
          />
          {status === "ready" ? (
            <footer className="mt-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t border-line pt-4 text-xs text-fg-muted">
              <p className="min-w-0">
                Rules choose them from the ad and your profile
                {madeBy ? (
                  <>
                    , and <span className="font-mono">{madeBy}</span> words them
                  </>
                ) : null}
                .
              </p>
              <Button
                size="sm"
                variant="ghost"
                title="What you've written, practised or marked stays."
                onClick={() => prepare.mutate()}
              >
                <RotateCw aria-hidden="true" />
                Find new ones
              </Button>
            </footer>
          ) : null}
        </>
      )}
      <Problem error={prepare.error} />
    </Card>
  );
}
