"use client";

import { ArrowLeft, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { PackCard } from "@/components/attachments/pack-card";
import { CvCard } from "@/components/cv/cv-card";
import { InterviewsCard, InvitedCard } from "@/components/interviews/interviews-card";
import { JOB_BACK_KEY } from "@/components/jobs/back-link";
import { ScoreMark } from "@/components/jobs/score";
import { SendIt } from "@/components/jobs/send-it";
import { AnswersCard } from "@/components/letters/answers-card";
import { LetterCard } from "@/components/letters/letter-card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Dotted } from "@/components/ui/dotted";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import { useApplication } from "@/lib/api/applications";
import type { ApplicationDetail } from "@/lib/api/client";
import { dateLabel, dayLabel, daysUntil } from "@/lib/applications";
import { cn } from "@/lib/cn";
import { closesSoon, placeLabel } from "@/lib/jobs";

import { HistoryCard } from "./history";
import { NextStepCard } from "./next-step";
import { RemoveDialog } from "./remove-dialog";
import { StageSteps } from "./stage-steps";

/** Until when they can apply, or that they can't any more. */
function LastDay({ job }: { job: ApplicationDetail["job"] }) {
  if (job.closed_at) {
    return (
      <p className="text-sm text-warning">
        This ad is no longer on the employer&apos;s site, so it&apos;s probably too late to apply.
      </p>
    );
  }
  if (!job.closes_on) return null;
  const over = daysUntil(job.closes_on) < 0;
  return (
    <p className={cn("text-sm", closesSoon(job.closes_on) ? "text-warning" : "text-fg-muted")}>
      {over
        ? `The last day to apply was ${dateLabel(job.closes_on)}. The ad is still up, so it may be worth asking.`
        : `Last day to apply: ${dayLabel(job.closes_on)}`}
    </p>
  );
}

function Header({ application }: { application: ApplicationDetail }) {
  const { job } = application;
  const router = useRouter();
  const [removing, setRemoving] = useState(false);
  return (
    <header className="space-y-5">
      <div className="flex items-start justify-between gap-6">
        <div className="min-w-0 space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-fg [overflow-wrap:anywhere]">{job.title}</h1>
          <Dotted className="text-fg-muted">
            <span className="font-medium text-fg">{job.company.name}</span>
            {placeLabel(job)}
          </Dotted>
        </div>
        {job.match ? <ScoreMark match={job.match} className="mt-1.5" /> : null}
      </div>
      <SendIt job={job} applyUrl={job.closed_at ? null : application.apply_url}>
        <ButtonLink href={`/jobs/${job.id}`} variant="secondary">
          See the ad
        </ButtonLink>
        <Button variant="ghost" onClick={() => setRemoving(true)}>
          <Trash2 aria-hidden="true" />
          Remove
        </Button>
      </SendIt>
      {application.stage === "saved" ? <LastDay job={job} /> : null}
      <RemoveDialog
        application={application}
        open={removing}
        onOpenChange={setRemoving}
        onRemoved={() => router.push("/applications")}
      />
    </header>
  );
}

export function ApplicationView({ id }: { id: string }) {
  const { data: application, isPending, error, refetch } = useApplication(id);
  useScrollToHash(application !== undefined);

  // The ad's page leads back here.
  useEffect(() => {
    sessionStorage.setItem(JOB_BACK_KEY, `/applications/${id}`);
  }, [id]);

  return (
    <article className="space-y-6">
      <Link
        href="/applications"
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to applications
      </Link>
      {isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <div data-wide className="space-y-8">
          {/* React puts this in front of the page's own title, so tabs can be told apart. */}
          <title>{`${application.job.title}, ${application.job.company.name} | Applications | Landswell`}</title>
          <Header application={application} />
          <StageSteps application={application} />
          <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
            <div className="min-w-0 space-y-6">
              <InterviewsCard application={application} />
              <CvCard application={application} />
              <LetterCard application={application} />
              <AnswersCard application={application} />
              <PackCard application={application} />
            </div>
            <aside className="min-w-0 space-y-6">
              <NextStepCard application={application} />
              <InvitedCard application={application} />
              <HistoryCard application={application} />
            </aside>
          </div>
        </div>
      )}
    </article>
  );
}
