"use client";

import { ArrowLeft, Check, Clock, LoaderCircle, RotateCw } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { FieldError } from "@/components/ui/field";
import { LoadError } from "@/components/ui/load-error";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { DocumentDetail, LineRange } from "@/lib/api/client";
import { ApiError, messageOf } from "@/lib/api/errors";
import { useDocument, useMe, useProfile, useReadDocument } from "@/lib/api/queries";
import { clockLabel } from "@/lib/documents";
import { postedPhrase } from "@/lib/jobs";

import { CvText } from "./cv-text";
import { ReviewForm } from "./review-form";

type Reading = ReturnType<typeof useReadDocument>;

const RULES_ONLY = "Fills in your skills, languages and links. You add jobs and studies yourself.";

/** Shown until there is a draft: being read, waiting for a model, or something went wrong. */
function Progress({ document, read }: { document: DocumentDetail; read: Reading }) {
  const error = messageOf(read.error);
  const usedUp = read.error instanceof ApiError && read.error.code === "daily_limit";

  if (document.status === "waiting") {
    return (
      <Card className="space-y-4" role="status">
        <div className="flex items-start gap-3">
          <Clock className="mt-0.5 size-5 shrink-0 text-warning" aria-hidden="true" />
          <div className="space-y-1">
            <h2 className="font-semibold text-fg">The free models are busy</h2>
            <p className="text-sm leading-relaxed text-fg-muted">
              CareerPilot tries again{document.next_try_at ? ` at ${clockLabel(document.next_try_at)}` : " soon"}.
              You can close this page. Your CV will be ready for you to check when you come back.
            </p>
          </div>
        </div>
        <div className="space-y-2 border-t border-line pt-4">
          <Button variant="secondary" size="sm" onClick={() => read.mutate("rules")} disabled={read.isPending}>
            Go on without a model
          </Button>
          <p className="text-xs text-fg-muted">{RULES_ONLY}</p>
        </div>
      </Card>
    );
  }

  if (error || document.status === "failed") {
    return (
      <Card className="space-y-4" role="alert">
        <div className="space-y-1">
          <h2 className="font-semibold text-fg">Your CV hasn&apos;t been read</h2>
          <FieldError>{error ?? "Something went wrong while reading it."}</FieldError>
        </div>
        <div className="flex flex-wrap gap-2">
          {usedUp ? null : (
            <Button size="sm" onClick={() => read.mutate("model")} disabled={read.isPending}>
              <RotateCw aria-hidden="true" />
              Try again
            </Button>
          )}
          <Button
            variant={usedUp ? "primary" : "secondary"}
            size="sm"
            onClick={() => read.mutate("rules")}
            disabled={read.isPending}
          >
            Go on without a model
          </Button>
        </div>
        <p className="text-xs text-fg-muted">{RULES_ONLY}</p>
      </Card>
    );
  }

  return (
    <Card className="flex items-start gap-3" role="status">
      <LoaderCircle className="mt-0.5 size-5 shrink-0 animate-spin text-accent-text" aria-hidden="true" />
      <div className="space-y-1">
        <h2 className="font-semibold text-fg">Reading your CV</h2>
        <p className="text-sm leading-relaxed text-fg-muted">
          This takes about ten seconds. CareerPilot sorts the text into jobs, studies and skills, and
          copies your own words. It doesn&apos;t rewrite anything.
        </p>
      </div>
    </Card>
  );
}

function SavedCard() {
  const wants = useMe().data?.preferences;
  const unsaid = wants && !(wants.job_titles.length && wants.locations.length);
  return (
    <Card className="space-y-5" role="status">
      <div className="flex items-start gap-3">
        <span className="grid size-6 shrink-0 place-items-center rounded-full bg-success/15 text-success ring-1 ring-success/40">
          <Check className="size-3.5" aria-hidden="true" />
        </span>
        <div className="space-y-1">
          <h2 className="font-semibold text-fg">This is your profile now</h2>
          <p className="max-w-prose text-sm leading-relaxed text-fg-muted">
            {unsaid
              ? "One thing is left: which jobs do you want, and where? Both count in every score, and your first picks come a minute later."
              : "Every open job has a score for how well it fits you, with the reasons."}
          </p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {unsaid ? (
          <ButtonLink href="/settings#preferences">Choose jobs and places</ButtonLink>
        ) : (
          <ButtonLink href="/today">See your best matches</ButtonLink>
        )}
        <ButtonLink href="/jobs" variant="secondary">
          See all jobs
        </ButtonLink>
      </div>
    </Card>
  );
}

/** What to know about this draft before checking it. */
function DraftNote({ document, read }: { document: DocumentDetail; read: Reading }) {
  const byRules = document.read_by === "rules";
  return (
    <div className="space-y-3 text-sm leading-relaxed text-fg-muted">
      <p className="max-w-prose">
        {byRules
          ? "No model has read this CV, so only your skills, languages and links are filled in. Add your jobs and studies below, or have it read now."
          : "Correct anything that's wrong and add what's missing. The points are copied from your CV word for word."}
        {document.applied_at
          ? ` You saved this CV to your profile ${postedPhrase(document.applied_at)}. Saving it again replaces your profile.`
          : ""}
      </p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button variant="secondary" size="sm" onClick={() => read.mutate("model")} disabled={read.isPending}>
          <RotateCw aria-hidden="true" />
          {byRules ? "Read it with a model" : "Read it again"}
        </Button>
        {byRules ? null : <span className="text-xs">Read by {document.read_by}</span>}
      </div>
      <Problem error={read.error} />
    </div>
  );
}

function Review({ document }: { document: DocumentDetail }) {
  const read = useReadDocument(document.id);
  const profile = useProfile();
  const [shown, setShown] = useState<LineRange | null>(null);
  const [textOpen, setTextOpen] = useState(false);
  const [saved, setSaved] = useState(false);
  const started = useRef(false);
  // Opening this CV again later shows it for another look.
  useOnLeave(() => setSaved(false));

  // A CV that was only stored gets read as soon as its page opens.
  const { mutate } = read;
  useEffect(() => {
    if (document.status !== "uploaded" || started.current) return;
    started.current = true;
    mutate("model");
  }, [document.status, mutate]);

  if (saved) return <SavedCard />;
  const { draft } = document;
  const ready = document.status === "ready" && draft !== null && draft !== undefined;

  return (
    <div data-wide className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,24rem)] xl:grid-cols-[minmax(0,1fr)_minmax(0,28rem)]">
      <div className="order-2 min-w-0 space-y-6 lg:order-1">
        {ready ? (
          <>
            <DraftNote document={document} read={read} />
            <ReviewForm
              key={document.read_at}
              document={document}
              draft={draft}
              profile={profile.data}
              onShowLines={(lines) => setShown({ ...lines })}
              onSaved={() => {
                setSaved(true);
                window.scrollTo({ top: 0 });
              }}
            />
          </>
        ) : (
          <Progress document={document} read={read} />
        )}
      </div>
      <div className="order-1 min-w-0 lg:order-2 lg:h-full">
        <CvText document={document} shown={shown} open={textOpen} onOpenChange={setTextOpen} />
      </div>
    </div>
  );
}

export function ReviewView({ id }: { id: string }) {
  const { data: document, isPending, error, refetch } = useDocument(id);

  return (
    <article className="space-y-6">
      <Link
        href="/documents"
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to documents
      </Link>
      {isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <>
          <header className="space-y-1.5">
            <h1 className="text-3xl font-bold tracking-tight text-fg">Check your CV</h1>
            <p className="text-sm text-fg-muted [overflow-wrap:anywhere]">{document.file_name}</p>
          </header>
          <Review document={document} />
        </>
      )}
    </article>
  );
}
