"use client";

import { Check } from "lucide-react";
import Link from "next/link";

import { Chip } from "@/components/ui/chip";
import { FieldError } from "@/components/ui/field";
import type { JobSkill, JobSummary } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useFeedback } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { EMPLOYMENT_LABELS, listedLabel, placeLabel, WORK_MODE_LABELS } from "@/lib/jobs";
import { languageName } from "@/lib/languages";
import { finnishChip } from "@/lib/requirements";

import { FeedbackIcons, TurnedDown } from "./feedback";
import { ScoreMark } from "./score";

export function JobChips({ job }: { job: JobSummary }) {
  const note = job.match?.note;
  const blocked = note && job.match?.limited_by === "language";
  // "Blocked by language (Finnish)" says it all. A second chip about Finnish would repeat it.
  const finnish = blocked ? null : finnishChip(job.finnish);
  return (
    <>
      {job.pasted ? <Chip>Added by you</Chip> : null}
      {job.work_mode ? <Chip>{WORK_MODE_LABELS[job.work_mode]}</Chip> : null}
      {job.employment_type ? <Chip>{EMPLOYMENT_LABELS[job.employment_type]}</Chip> : null}
      {job.language && job.language !== "en" ? <Chip>Ad in {languageName(job.language)}</Chip> : null}
      {finnish ? <Chip tone={finnish.tone}>{finnish.label}</Chip> : null}
      {note ? <Chip tone="warning">{note}</Chip> : null}
      {job.match && !job.match.in_my_places ? <Chip>Outside your places</Chip> : null}
    </>
  );
}

/** A skill the ad names, with a check mark when it's on the profile. */
export function SkillName({ skill }: { skill: JobSkill }) {
  return (
    <span className={cn("inline-flex items-center gap-1", skill.have && "text-fg")}>
      {skill.have ? <Check className="size-3 shrink-0 text-success" aria-hidden="true" /> : null}
      {skill.name}
      {skill.have ? <span className="sr-only"> (on your profile)</span> : null}
    </span>
  );
}

export function JobCard({ job, showTurnedDown = false }: { job: JobSummary; showTurnedDown?: boolean }) {
  const feedback = useFeedback(job.id);
  if (job.feedback === "bad" && !showTurnedDown) return <TurnedDown job={job} feedback={feedback} />;
  return (
    <li className="group relative rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          <h3 className="font-semibold leading-snug text-fg group-hover:text-accent-text">
            {/* The link covers the whole card, and the buttons lie on top of it. */}
            <Link
              href={`/jobs/${job.id}`}
              className="outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:outline-2 focus-visible:after:outline-offset-2 focus-visible:after:outline-hue"
            >
              {job.title}
            </Link>
          </h3>
          <p className="text-sm text-fg-muted">
            <span className="text-fg">{job.company.name}</span>
            <span aria-hidden="true"> · </span>
            {placeLabel(job)}
          </p>
        </div>
        {job.match ? <ScoreMark match={job.match} /> : null}
      </div>
      {job.skills.length ? (
        <ul className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-fg-muted" aria-label="Skills it asks for">
          {job.skills.map((skill) => (
            <li key={skill.slug}>
              <SkillName skill={skill} />
            </li>
          ))}
        </ul>
      ) : null}
      <div className="mt-3 flex items-end justify-between gap-4">
        <div className="flex flex-wrap gap-1.5">
          <JobChips job={job} />
        </div>
        <div className="flex shrink-0 items-center gap-2 text-xs text-fg-muted">
          {listedLabel(job.listed_at)}
          <FeedbackIcons job={job} feedback={feedback} />
        </div>
      </div>
      <FieldError>{messageOf(feedback.error)}</FieldError>
    </li>
  );
}
