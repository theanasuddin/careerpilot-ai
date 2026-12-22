"use client";

import Link from "next/link";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { LoadError } from "@/components/ui/load-error";
import { PulseDot } from "@/components/ui/pulse-dot";
import { Skeleton } from "@/components/ui/skeleton";
import { timeLabel } from "@/lib/agent";
import type { ApplicationDetail, LetterInput, WrittenText, WrittenTexts } from "@/lib/api/client";
import { useMe } from "@/lib/api/queries";
import { useSaveOwnLetter, useTexts, useWriteLetter } from "@/lib/api/texts";
import { letterName } from "@/lib/letters";

import { LetterEditor } from "./letter-editor";
import { LetterForm } from "./letter-form";
import { LetterText } from "./letter-text";
import { LetterView } from "./letter-view";
import { WritingSteps } from "./writing-steps";

type Mode = "letter" | "new" | "own";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** Why the last try brought nothing, and a way to try again. */
function Problem({ letter, pending, onRetry }: { letter: WrittenText; pending: boolean; onRetry: () => void }) {
  const { problem, retry_at: retryAt } = letter;
  if (!problem) return null;
  const free = retryAt ? new Date(retryAt) : null;
  const said = {
    models_busy: `The free models are all busy. ${free && free > new Date() ? `The first one is free again at ${timeLabel(free)}.` : "Try again in a few minutes."}`,
    models_missing: "There's no model on this server that could write one.",
    broke_off: "The last draft broke off halfway.",
  }[problem];
  return (
    <div role="status" className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-lg bg-surface px-4 py-3 text-sm text-fg ring-1 ring-line">
      <p>{said}</p>
      {problem === "models_missing" ? null : (
        <Button size="sm" variant="secondary" disabled={pending} onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

/** A letter at work, step by step. The one from before stays in sight. */
function BeingWritten({ letter, titleId }: { letter: WrittenText; titleId: string }) {
  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h2 id={titleId} className="text-lg font-semibold leading-tight text-fg">
          Cover letter
        </h2>
        <p role="status" className="flex items-start gap-2 text-sm text-fg-muted">
          <PulseDot className="relative mt-1.5 size-2" />
          Being written. You can leave this page, and it will be here when you&apos;re back.
        </p>
      </header>
      <WritingSteps steps={letter.steps} />
      {letter.body ? (
        <div className="opacity-50">
          <LetterText letter={letter} />
        </div>
      ) : null}
    </div>
  );
}

function Letters({
  application,
  texts,
  titleId,
}: {
  application: ApplicationDetail;
  texts: WrittenTexts;
  titleId: string;
}) {
  const { data: me } = useMe();
  const write = useWriteLetter(application.id);
  const own = useSaveOwnLetter(application.id);
  const [mode, setMode] = useState<Mode>("letter");
  const { letter, can_write: canWrite } = texts;
  const there = letter && letter.body ? letter : null;
  const sent = application.stage !== "saved";

  function start(wanted: LetterInput) {
    write.mutate(wanted, { onSuccess: () => setMode("letter") });
  }

  if (letter?.status === "writing") return <BeingWritten letter={letter} titleId={titleId} />;

  if (mode === "own") {
    return (
      <>
        <CardHeader id={titleId} title="Your own letter" description="It gets the same two checks as a draft." />
        <LetterEditor
          button="Check it"
          pending={own.isPending}
          error={own.error}
          onSave={(body) => own.mutate(body, { onSuccess: () => setMode("letter") })}
          onCancel={() => setMode("letter")}
        />
      </>
    );
  }

  // It's too late for a draft to be the first thing they see.
  if (!letter && sent && mode === "letter") {
    return (
      <>
        <CardHeader
          id={titleId}
          title="Cover letter"
          description="If you sent one, keep a copy here. It's good to have when they call."
        />
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => setMode("own")}>
            Paste the one you sent
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setMode("new")}>
            Write a draft
          </Button>
        </div>
      </>
    );
  }

  const problem = letter ? (
    <Problem
      letter={letter}
      pending={write.isPending}
      onRetry={() => start(write.variables ?? { own_words: letter.own_words, short: letter.short })}
    />
  ) : null;

  if (there && mode === "letter") {
    return (
      <div className="space-y-5">
        <LetterView
          key={there.id}
          applicationId={application.id}
          letter={there}
          titleId={titleId}
          name={letterName(me?.profile.full_name ?? null, application.job.company.name)}
          onNew={() => setMode("new")}
        />
        {problem}
      </div>
    );
  }

  return (
    <>
      <CardHeader
        id={titleId}
        title={there ? "A new draft" : "Cover letter"}
        description={
          there
            ? "The letter you have stays until the new one is done, and you can switch back after that."
            : "Four short paragraphs about what you've done, and what it has to do with this job."
        }
      />
      <div className="space-y-5">
        {there ? null : problem}
        {canWrite ? (
          <LetterForm
            texts={texts}
            language={application.job.language}
            starting={write.isPending}
            error={write.error}
            onWrite={start}
            onOwn={() => setMode("own")}
            onCancel={there || sent ? () => setMode("letter") : undefined}
          />
        ) : (
          <p className="text-sm leading-relaxed text-fg-muted">
            Your profile has no work or projects to write about yet.{" "}
            <Link href="/documents" className={linkClasses}>
              Upload your CV
            </Link>{" "}
            or{" "}
            <Link href="/profile" className={linkClasses}>
              add them yourself
            </Link>
            .
          </p>
        )}
      </div>
    </>
  );
}

/** The cover letter for one application, from an empty page to one that's ready to send. */
export function LetterCard({ application }: { application: ApplicationDetail }) {
  const titleId = useId();
  const { data: texts, error, refetch } = useTexts(application.id);
  return (
    <Card id="letter" aria-labelledby={titleId} className="scroll-mt-24">
      {texts ? (
        <Letters application={application} texts={texts} titleId={titleId} />
      ) : (
        <>
          <CardHeader id={titleId} title="Cover letter" />
          {error ? <LoadError error={error} onRetry={() => void refetch()} /> : <Skeleton className="h-40 rounded-lg" />}
        </>
      )}
    </Card>
  );
}
