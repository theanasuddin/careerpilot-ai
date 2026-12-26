"use client";

import { ArrowLeft, Plus } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import { useApplication } from "@/lib/api/applications";
import type { ApplicationDetail, Interview, Preparation } from "@/lib/api/client";
import { usePreparation, usePrepare } from "@/lib/api/interviews";
import { daysUntil } from "@/lib/applications";
import { lastOf, whenLabel } from "@/lib/interviews";

import { DayCard, GoodToKnow } from "./day-card";
import { ForThemCard } from "./for-them-card";
import { CalendarButton, InterviewFacts, InterviewMenu, WayThere } from "./interview-facts";
import { InterviewDialog } from "./interview-form";
import { LookingBack } from "./looking-back";
import { QuestionsCard } from "./questions-card";
import { TakeAlongCard } from "./take-along-card";

/** As long as an interview is what's on someone's mind. */
const JUST_OVER = 7;

/** The next interview, with the way there. */
function NextOne({ application, ahead }: { application: ApplicationDetail; ahead: Interview[] }) {
  const titleId = useId();
  const [adding, setAdding] = useState(false);
  const [next, ...later] = ahead;
  const add = (
    <>
      <Button size={next ? "sm" : "md"} variant={next ? "ghost" : "primary"} onClick={() => setAdding(true)}>
        <Plus aria-hidden="true" />
        {next ? "Add another" : "Add the interview"}
      </Button>
      <InterviewDialog applicationId={application.id} open={adding} onOpenChange={setAdding} />
    </>
  );
  if (!next) {
    return (
      <Card aria-labelledby={titleId}>
        <CardHeader
          id={titleId}
          title="When is it?"
          description="Paste the invitation. Then the questions come in the order that fits it, and you get an email the evening before with all you need."
          stacks
          alone
          action={application.stage === "closed" ? undefined : add}
        />
      </Card>
    );
  }
  return (
    <Card aria-labelledby={titleId} className="space-y-5">
      <CardHeader
        id={titleId}
        title={next.name}
        alone
        action={<InterviewMenu applicationId={application.id} interview={next} />}
      />
      <InterviewFacts interview={next} />
      <div className="flex flex-wrap items-center gap-3">
        <WayThere interview={next} />
        <CalendarButton application={application} interview={next} />
        {add}
      </div>
      {later.length ? (
        <ul className="space-y-2 border-t border-line pt-4 text-sm text-fg-muted" aria-label="After that">
          {later.map((interview) => (
            <li key={interview.id} className="flex items-center justify-between gap-3">
              <span className="min-w-0 [overflow-wrap:anywhere]">
                Then {interview.name}: <span className="text-fg">{whenLabel(interview)}</span>
              </span>
              <InterviewMenu applicationId={application.id} interview={interview} />
            </li>
          ))}
        </ul>
      ) : null}
    </Card>
  );
}

function Preparing({ application, preparation }: { application: ApplicationDetail; preparation: Preparation }) {
  const { id, stage, interviews } = application;
  const prepare = usePrepare(id);
  const ahead = interviews.filter(({ over }) => !over);
  const last = lastOf(interviews);
  const justOver = last !== undefined && !ahead.length && -daysUntil(last.on) <= JUST_OVER;

  // Someone who has an interview wants the questions, so nobody has to press for them.
  const begun = useRef(false);
  const wanted = preparation.status === "none" && (stage === "interview" || ahead.length > 0);
  const { mutate } = prepare;
  useEffect(() => {
    if (!wanted || begun.current) return;
    begun.current = true;
    mutate();
  }, [wanted, mutate]);

  const lookingBack = last ? <LookingBack application={application} interview={last} preparation={preparation} /> : null;
  return (
    <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="min-w-0 space-y-6">
        {justOver ? lookingBack : null}
        {justOver ? null : <NextOne application={application} ahead={ahead} />}
        <QuestionsCard applicationId={id} preparation={preparation} prepare={prepare} />
        {preparation.status === "writing" || prepare.isPending ? null : (
          <ForThemCard applicationId={id} preparation={preparation} />
        )}
        {justOver ? <NextOne application={application} ahead={ahead} /> : lookingBack}
      </div>
      <aside className="min-w-0 space-y-6">
        <DayCard applicationId={id} preparation={preparation} />
        {preparation.take_along ? (
          <TakeAlongCard
            applicationId={id}
            papers={preparation.take_along}
            inFinland={application.job.countries.includes("FI")}
          />
        ) : null}
        <GoodToKnow notes={preparation.good_to_know} />
      </aside>
    </div>
  );
}

/** Everything for the interviews of an application. */
export function InterviewView({ applicationId }: { applicationId: string }) {
  const application = useApplication(applicationId);
  const preparation = usePreparation(applicationId);
  const queries = [application, preparation];
  const error = queries.find((query) => query.error && !query.data)?.error;

  return (
    <article className="space-y-6">
      <Link
        href={`/applications/${applicationId}`}
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to the application
      </Link>
      {application.data && preparation.data ? (
        <div data-wide className="space-y-8">
          {/* React puts this in front of the page's own title, so tabs can be told apart. */}
          <title>{`Interview at ${application.data.job.company.name} | Applications | Landswell`}</title>
          <header className="space-y-2 [overflow-wrap:anywhere]">
            <h1 className="text-3xl font-bold tracking-tight text-fg">
              Interview at {application.data.job.company.name}
            </h1>
            <p className="text-fg-muted">{application.data.job.title}</p>
          </header>
          <Preparing application={application.data} preparation={preparation.data} />
        </div>
      ) : error ? (
        <LoadError
          error={error}
          onRetry={() => {
            for (const query of queries) if (query.error) void query.refetch();
          }}
        />
      ) : (
        <div className="space-y-4">
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-40 rounded-xl" />
          <Skeleton className="h-96 rounded-lg" />
        </div>
      )}
    </article>
  );
}
