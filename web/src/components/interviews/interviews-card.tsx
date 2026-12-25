"use client";

import { Check, MessagesSquare, Plus } from "lucide-react";
import { useId, useState } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import type { ApplicationDetail, Interview } from "@/lib/api/client";
import { pastPhrase } from "@/lib/applications";

import { CalendarButton, InterviewFacts, InterviewMenu, WayThere } from "./interview-facts";
import { InterviewDialog } from "./interview-form";

/** "First call, on 14 Dec", for one that's over. */
function Past({ applicationId, interview }: { applicationId: string; interview: Interview }) {
  return (
    <li className="flex items-center justify-between gap-3 text-sm text-fg-muted">
      <span className="flex min-w-0 items-start gap-2.5">
        <Check className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        <span className="[overflow-wrap:anywhere]">
          {interview.name}, {pastPhrase(interview.on)}
        </span>
      </span>
      <InterviewMenu applicationId={applicationId} interview={interview} />
    </li>
  );
}

function Ahead({ application, interview }: { application: ApplicationDetail; interview: Interview }) {
  return (
    <li className="space-y-4 py-5 first:pt-0">
      <div className="flex items-start justify-between gap-3">
        <h3 className="font-medium text-fg [overflow-wrap:anywhere]">{interview.name}</h3>
        <InterviewMenu applicationId={application.id} interview={interview} />
      </div>
      <InterviewFacts interview={interview} />
      <div className="flex flex-wrap items-center gap-3">
        <WayThere interview={interview} />
        <CalendarButton application={application} interview={interview} />
      </div>
    </li>
  );
}

/** When the interviews are, and the way to get ready for them. */
export function InterviewsCard({ application }: { application: ApplicationDetail }) {
  const titleId = useId();
  const [adding, setAdding] = useState(false);
  const { id, stage, interviews, job } = application;
  if (stage !== "interview" && !interviews.length) return null;
  const ahead = interviews.filter(({ over }) => !over);
  const past = interviews.filter(({ over }) => over);
  const open = stage !== "closed";

  return (
    <Card id="interviews" aria-labelledby={titleId} className="scroll-mt-24">
      <CardHeader
        id={titleId}
        title="Interviews"
        description={
          interviews.length
            ? undefined
            : "When is it? Paste the invitation, and the day, the place and the people are filled in for you."
        }
        action={
          interviews.length && open ? (
            <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>
              <Plus aria-hidden="true" />
              Add
            </Button>
          ) : undefined
        }
      />
      {ahead.length ? (
        <ul className="mb-5 divide-y divide-line border-b border-line">
          {ahead.map((interview) => (
            <Ahead key={interview.id} application={application} interview={interview} />
          ))}
        </ul>
      ) : null}
      {past.length ? (
        <ul className="mb-5 space-y-1" aria-label="Over">
          {past.map((interview) => (
            <Past key={interview.id} applicationId={id} interview={interview} />
          ))}
        </ul>
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        {interviews.length ? null : (
          <Button onClick={() => setAdding(true)}>
            <Plus aria-hidden="true" />
            Add an interview
          </Button>
        )}
        <ButtonLink
          href={`/applications/${id}/interview`}
          variant={ahead.length ? "primary" : "secondary"}
          className="max-w-full"
        >
          <MessagesSquare aria-hidden="true" />
          <span className="truncate">
            {ahead.length || !past.length ? `Get ready for ${job.company.name}` : "Your preparation"}
          </span>
        </ButtonLink>
      </div>
      <InterviewDialog applicationId={id} open={adding} onOpenChange={setAdding} />
    </Card>
  );
}

/** For someone who waits for an answer. */
export function InvitedCard({ application: { id, stage, interviews } }: { application: ApplicationDetail }) {
  const titleId = useId();
  const [adding, setAdding] = useState(false);
  if (stage !== "applied" || interviews.length) return null;
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="Invited to an interview?"
        description="Paste the invitation, and we'll note down the day, the place and the people, and get you ready."
      />
      <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>
        <Plus aria-hidden="true" />
        Add an interview
      </Button>
      <InterviewDialog applicationId={id} open={adding} onOpenChange={setAdding} />
    </Card>
  );
}
