import { Check } from "lucide-react";
import Link from "next/link";

import { Chip } from "@/components/ui/chip";
import type { JobSkill, JobSummary } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { EMPLOYMENT_LABELS, placeLabel, postedLabel, WORK_MODE_LABELS } from "@/lib/jobs";
import { languageName } from "@/lib/languages";
import { finnishChip } from "@/lib/requirements";

export function JobChips({ job }: { job: JobSummary }) {
  const finnish = finnishChip(job.finnish);
  return (
    <>
      {job.pasted ? <Chip>Added by you</Chip> : null}
      {job.work_mode ? <Chip>{WORK_MODE_LABELS[job.work_mode]}</Chip> : null}
      {job.employment_type ? <Chip>{EMPLOYMENT_LABELS[job.employment_type]}</Chip> : null}
      {job.language && job.language !== "en" ? <Chip>Ad in {languageName(job.language)}</Chip> : null}
      {finnish ? <Chip tone={finnish.tone}>{finnish.label}</Chip> : null}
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

export function JobCard({ job }: { job: JobSummary }) {
  return (
    <li>
      <Link
        href={`/jobs/${job.id}`}
        className="group block rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0 space-y-1">
            <h3 className="font-semibold leading-snug text-fg group-hover:text-accent-text">{job.title}</h3>
            <p className="text-sm text-fg-muted">
              <span className="text-fg">{job.company.name}</span>
              <span aria-hidden="true"> · </span>
              {placeLabel(job)}
            </p>
          </div>
          <span className="shrink-0 pt-0.5 text-xs text-fg-muted">{postedLabel(job.listed_at)}</span>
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
        <div className="mt-3 flex flex-wrap gap-1.5 empty:hidden">
          <JobChips job={job} />
        </div>
      </Link>
    </li>
  );
}
