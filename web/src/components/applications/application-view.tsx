"use client";

import { ArrowLeft, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { CvCard } from "@/components/cv/cv-card";
import { JOB_BACK_KEY } from "@/components/jobs/back-link";
import { ScoreMark } from "@/components/jobs/score";
import { SendIt } from "@/components/jobs/send-it";
import { AnswersCard } from "@/components/letters/answers-card";
import { LetterCard } from "@/components/letters/letter-card";
import { Button, ButtonLink } from "@/components/ui/button";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import { useApplication } from "@/lib/api/applications";
import type { ApplicationDetail } from "@/lib/api/client";
import { placeLabel } from "@/lib/jobs";

import { HistoryCard } from "./history";
import { NextStepCard } from "./next-step";
import { RemoveDialog } from "./remove-dialog";
import { StageSteps } from "./stage-steps";

function Header({ application }: { application: ApplicationDetail }) {
  const { job } = application;
  const router = useRouter();
  const [removing, setRemoving] = useState(false);
  return (
    <header className="space-y-5">
      <div className="flex items-start justify-between gap-6">
        <div className="min-w-0 space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-fg [overflow-wrap:anywhere]">{job.title}</h1>
          <p className="text-fg-muted">
            <span className="font-medium text-fg">{job.company.name}</span>
            <span aria-hidden="true"> · </span>
            {placeLabel(job)}
          </p>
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
      {application.stage === "saved" && job.closed_at ? (
        <p className="text-sm text-warning">This ad is no longer on the employer&apos;s site, so it&apos;s probably too late to apply.</p>
      ) : null}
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
          <title>{`${application.job.title}, ${application.job.company.name} | Applications | CareerPilot`}</title>
          <Header application={application} />
          <StageSteps application={application} />
          <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
            <div className="min-w-0 space-y-6">
              <CvCard application={application} />
              <LetterCard application={application} />
              <AnswersCard application={application} />
            </div>
            <aside className="min-w-0 space-y-6">
              <NextStepCard application={application} />
              <HistoryCard application={application} />
            </aside>
          </div>
        </div>
      )}
    </article>
  );
}
