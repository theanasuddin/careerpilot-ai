"use client";

import { Check } from "lucide-react";
import Link from "next/link";

import { Chip } from "@/components/ui/chip";
import { Dotted } from "@/components/ui/dotted";
import { Problem } from "@/components/ui/problem";
import type { JobSkill, JobSummary } from "@/lib/api/client";
import { useFeedback, useSaveJob } from "@/lib/api/queries";
import { isGoodNews, whereLabel } from "@/lib/applications";
import { cn } from "@/lib/cn";
import {
  closesSoon,
  closingLabel,
  EMPLOYMENT_LABELS,
  listedLabel,
  placeLabel,
  WORK_MODE_LABELS,
} from "@/lib/jobs";
import { languageName } from "@/lib/languages";
import { finnishChip } from "@/lib/requirements";

import { FeedbackIcons, TurnedDown } from "./feedback";
import { SaveIcon } from "./save-button";
import { ScoreMark } from "./score";

/** Until when someone can apply, if the ad says so. */
export function ClosingChip({ job }: { job: Pick<JobSummary, "closed_at" | "closes_on"> }) {
  if (job.closed_at) return <Chip tone="warning">Ad closed</Chip>;
  if (!job.closes_on) return null;
  return <Chip tone={closesSoon(job.closes_on) ? "warning" : "muted"}>{closingLabel(job.closes_on)}</Chip>;
}

export function JobChips({ job }: { job: JobSummary }) {
  const note = job.match?.note;
  const blocked = note && job.match?.limited_by === "language";
  // "Blocked by language (Finnish)" says it all. A second chip about Finnish would repeat it.
  const finnish = blocked ? null : finnishChip(job.finnish);
  const { application } = job;
  return (
    <>
      {application && application.stage !== "saved" ? (
        <Chip tone={isGoodNews(application) ? "success" : "muted"}>{whereLabel(application)}</Chip>
      ) : null}
      <ClosingChip job={job} />
      {job.mine ? <Chip>Added by you</Chip> : null}
      {job.made_up ? <Chip>Made up for the demo</Chip> : null}
      {job.salary ? <Chip>{job.salary}</Chip> : null}
      {job.work_mode ? <Chip>{WORK_MODE_LABELS[job.work_mode]}</Chip> : null}
      {job.employment_type ? <Chip>{EMPLOYMENT_LABELS[job.employment_type]}</Chip> : null}
      {job.language && job.language !== "en" ? <Chip>Ad in {languageName(job.language)}</Chip> : null}
      {finnish ? <Chip tone={finnish.tone}>{finnish.label}</Chip> : null}
      {note ? <Chip tone="warning">{note}</Chip> : null}
      {job.match && !job.match.in_my_places ? <Chip>Outside your places</Chip> : null}
    </>
  );
}

/** A skill the ad names, with a check mark when it's on the profile, or when one there brings it along. */
export function SkillName({ skill }: { skill: JobSkill }) {
  return (
    <span
      className={cn("inline-flex items-center gap-1", skill.have && "text-fg")}
      title={skill.through ? `You know ${skill.through}` : undefined}
    >
      {skill.have ? <Check className="size-3 shrink-0 text-success" aria-hidden="true" /> : null}
      {skill.name}
      {skill.have ? (
        <span className="sr-only"> ({skill.through ? `you know ${skill.through}` : "on your profile"})</span>
      ) : null}
    </span>
  );
}

export function JobCard({
  job,
  note,
  isNew = false,
  href = `/jobs/${job.id}`,
  showTurnedDown = false,
}: {
  job: JobSummary;
  /** What the agent says about it, in place of the skills. */
  note?: string | null;
  /** Says that it's new, next to others that aren't. */
  isNew?: boolean;
  href?: string;
  showTurnedDown?: boolean;
}) {
  const feedback = useFeedback(job.id);
  const save = useSaveJob(job.id);
  if (job.feedback === "bad" && !showTurnedDown) return <TurnedDown job={job} feedback={feedback} />;
  return (
    // The keys on the Jobs page find their way by `data-job` and `data-key`.
    <li
      data-job={job.id}
      className="group relative scroll-my-6 rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          <h3 className="font-semibold leading-snug text-fg group-hover:text-accent-text">
            {/* The link covers the whole card, and the buttons lie on top of it. */}
            <Link
              href={href}
              data-key="enter"
              className="outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:outline-2 focus-visible:after:outline-offset-2 focus-visible:after:outline-hue"
            >
              {job.title}
            </Link>
          </h3>
          <Dotted className="text-sm text-fg-muted">
            <span className="text-fg">{job.company.name}</span>
            {placeLabel(job)}
          </Dotted>
        </div>
        {job.match ? <ScoreMark match={job.match} /> : null}
      </div>
      {note ? (
        <p className="mt-2.5 max-w-prose text-sm leading-relaxed text-fg-muted">{note}</p>
      ) : job.skills.length ? (
        <ul className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-fg-muted" aria-label="Skills it asks for">
          {job.skills.map((skill) => (
            <li key={skill.slug}>
              <SkillName skill={skill} />
            </li>
          ))}
        </ul>
      ) : null}
      {/* On phones the date and the buttons get a line of their own. */}
      <div className="mt-3 flex items-end justify-between gap-x-4 gap-y-3 max-sm:flex-col max-sm:items-stretch">
        <div className="flex flex-wrap gap-1.5 empty:hidden">
          {isNew ? <Chip tone="plain">New</Chip> : null}
          <JobChips job={job} />
        </div>
        <div className="ml-auto flex shrink-0 items-center gap-2 text-xs text-fg-muted max-sm:ml-0 max-sm:justify-between">
          {listedLabel(job.listed_at)}
          {/* These lie on top of the link that covers the card. */}
          <div className="relative z-10 -my-1.5 -mr-2 flex">
            <SaveIcon job={job} save={save} />
            <FeedbackIcons job={job} feedback={feedback} />
          </div>
        </div>
      </div>
      <Problem error={feedback.error ?? save.error} />
    </li>
  );
}
