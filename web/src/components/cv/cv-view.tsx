"use client";

import { ArrowLeft, Plus } from "lucide-react";
import Link from "next/link";
import { Fragment, useId, useRef } from "react";

import { useAddingSkills } from "@/components/profile/use-adding-skills";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import { useApplication } from "@/lib/api/applications";
import type { ApplicationDetail, CvForJob } from "@/lib/api/client";
import { useCv, useCvLength } from "@/lib/api/cvs";
import { useMe } from "@/lib/api/queries";
import { inPages } from "@/lib/design";

import { CvExports } from "./cv-exports";
import { CvSheet } from "./cv-sheet";
import { SuggestionsCard } from "./suggestions-card";

function TakeIt({ application, cv }: { application: ApplicationDetail; cv: CvForJob }) {
  const titleId = useId();
  const { data: length } = useCvLength(application.id, cv.status !== "writing");
  const { open } = cv;
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="Take it with you"
        description={`One column and plain headings, so the employer's system can read it.${length ? ` It takes ${inPages(length.pages)}.` : ""}`}
      />
      {length?.at_most && length.pages > length.at_most ? (
        <CheckNote className="mb-4">
          You want {inPages(length.at_most)} at most, and it doesn&apos;t fit. Leave out what this job doesn&apos;t need.
        </CheckNote>
      ) : null}
      <CvExports applicationId={application.id} />
      {open ? (
        <p className="mt-3 text-sm leading-relaxed text-fg-muted">
          {open === 1 ? "The suggestion you haven't decided on isn't" : `The ${open} suggestions you haven't decided on aren't`} in
          the file.
        </p>
      ) : null}
    </Card>
  );
}

/** What the ad insists on, to add with one press by someone who knows it. */
function Gaps({ gaps }: { gaps: string[][] }) {
  const titleId = useId();
  const { add, busy, says } = useAddingSkills();
  return (
    <>
      {gaps.length ? (
        <Card aria-labelledby={titleId}>
          <CardHeader
            id={titleId}
            title="What your profile doesn't show"
            description="The ad asks for these. Add the ones you could talk about in an interview."
          />
          <ul className="flex flex-wrap items-center gap-2">
            {gaps.map((names) => (
              <li key={names.join()} className="flex flex-wrap items-center gap-2 text-xs text-fg-muted">
                {names.map((name, index) => (
                  <Fragment key={name}>
                    {index ? "or" : null}
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={busy}
                      onClick={() => add([name])}
                      aria-label={`Add ${name} to your profile`}
                    >
                      <Plus aria-hidden="true" />
                      {name}
                    </Button>
                  </Fragment>
                ))}
              </li>
            ))}
          </ul>
          <p className="mt-4 text-sm leading-relaxed text-fg-muted">
            Better still, say where you&apos;ve worked with it, in the lines of a job on{" "}
            <Link href="/profile" className="font-medium text-accent-text underline-offset-4 hover:underline">
              your profile
            </Link>
            .
          </p>
        </Card>
      ) : null}
      {says}
    </>
  );
}

/** The CV for one job: what to change, the CV itself, and taking it along. */
export function CvView({ applicationId }: { applicationId: string }) {
  const application = useApplication(applicationId);
  const cv = useCv(applicationId);
  const me = useMe();
  const sheet = useRef<HTMLElement>(null);
  const queries = [application, cv, me];
  const error = queries.find((query) => query.error)?.error;

  function showFirst() {
    const first = sheet.current?.querySelector("[data-open]");
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    first?.scrollIntoView({ block: "center", behavior: still ? "auto" : "smooth" });
    first?.querySelector("button")?.focus({ preventScroll: true });
  }

  return (
    <article className="space-y-6">
      <Link
        href={`/applications/${applicationId}`}
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to the application
      </Link>
      {application.data && cv.data && me.data ? (
        <div data-wide className="space-y-8">
          {/* React puts this in front of the page's own title, so tabs can be told apart. */}
          <title>{`CV for ${application.data.job.company.name} | Applications | Landswell`}</title>
          <header className="space-y-2">
            <h1 className="text-3xl font-bold tracking-tight text-fg [overflow-wrap:anywhere]">
              CV for {application.data.job.company.name}
            </h1>
            <p className="text-fg-muted">{application.data.job.title}</p>
          </header>
          <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
            <div className="min-w-0 space-y-6">
              <SuggestionsCard applicationId={applicationId} cv={cv.data} onShowFirst={showFirst} />
              <CvSheet ref={sheet} applicationId={applicationId} cv={cv.data} profile={me.data.profile} />
            </div>
            <aside className="min-w-0 space-y-6 xl:sticky xl:top-8">
              <TakeIt application={application.data} cv={cv.data} />
              <Gaps gaps={cv.data.gaps} />
            </aside>
          </div>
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
