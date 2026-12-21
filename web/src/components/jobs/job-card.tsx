import Link from "next/link";

import { Chip } from "@/components/ui/chip";
import type { JobSummary } from "@/lib/api/client";
import {
  EMPLOYMENT_LABELS,
  languageName,
  placeLabel,
  postedLabel,
  WORK_MODE_LABELS,
} from "@/lib/jobs";

export function JobChips({ job }: { job: JobSummary }) {
  return (
    <>
      {job.work_mode ? <Chip>{WORK_MODE_LABELS[job.work_mode]}</Chip> : null}
      {job.employment_type ? <Chip>{EMPLOYMENT_LABELS[job.employment_type]}</Chip> : null}
      {job.language && job.language !== "en" ? <Chip>Ad in {languageName(job.language)}</Chip> : null}
    </>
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
        <div className="mt-3 flex flex-wrap gap-1.5 empty:hidden">
          <JobChips job={job} />
        </div>
      </Link>
    </li>
  );
}
