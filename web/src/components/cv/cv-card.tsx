"use client";

import { useId } from "react";

import { ButtonLink } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { LoadError } from "@/components/ui/load-error";
import { PulseDot } from "@/components/ui/pulse-dot";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApplicationDetail, CvForJob } from "@/lib/api/client";
import { useCv, useCvLength } from "@/lib/api/cvs";
import { useMe } from "@/lib/api/queries";
import { changesLabel, cvName, suggestionsLabel } from "@/lib/cv";
import { inPages } from "@/lib/design";

import { CvExports } from "./cv-exports";

function Standing({ cv: { status, open, accepted }, pages }: { cv: CvForJob; pages?: number }) {
  if (status === "writing") {
    return (
      <span className="flex items-start gap-2">
        <PulseDot className="relative mt-1.5 size-2" />
        Being read next to the ad right now.
      </span>
    );
  }
  if (open) return `${suggestionsLabel(open)}. Your profile stays as it is.`;
  if (accepted) return `Ready with ${changesLabel(accepted)}${pages ? `, on ${inPages(pages)}` : ""}.`;
  return "Your profile as a CV, with what this job asks for on top.";
}

/** The CV on the page of an application. Changing it takes more room, so that's a page of its own. */
export function CvCard({ application }: { application: ApplicationDetail }) {
  const titleId = useId();
  const { data: cv, error, refetch } = useCv(application.id);
  const { data: me } = useMe();
  const ready = Boolean(cv && cv.status !== "writing" && !cv.open && cv.accepted);
  const { data: length } = useCvLength(application.id, ready);
  if (error && !cv) {
    return (
      <Card aria-labelledby={titleId}>
        <CardHeader id={titleId} title="CV" />
        <LoadError error={error} onRetry={() => void refetch()} />
      </Card>
    );
  }
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="CV"
        description={cv ? <Standing cv={cv} pages={length?.pages} /> : <Skeleton className="h-4 w-64" />}
        action={
          <ButtonLink
            href={`/applications/${application.id}/cv`}
            size="sm"
            variant={cv?.open ? "primary" : "secondary"}
          >
            {cv?.open ? "Go through them" : ready ? "Open" : "Get it ready"}
          </ButtonLink>
        }
        alone={!ready}
        stacks={!ready}
      />
      {ready ? (
        <CvExports
          applicationId={application.id}
          name={cvName(me?.profile.full_name ?? null, application.job.company.name)}
        />
      ) : null}
    </Card>
  );
}
