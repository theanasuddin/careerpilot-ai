"use client";

import { JobCard } from "@/components/jobs/job-card";
import { timeLabel } from "@/lib/agent";
import { usePicks } from "@/lib/api/queries";
import { daysUntil, isoDay } from "@/lib/applications";

import { Section } from "./section";

/** The few jobs that the scout picked since yesterday, with a reason for each. */
export function DailyPicks() {
  const { data: picks } = usePicks();
  if (!picks) return null;
  const made = new Date(picks.created_at);
  const today = daysUntil(isoDay(made)) === 0;
  if (!picks.picked) {
    // That it looked and found nothing is only worth a line, and only on the same day.
    return today ? (
      <p className="text-sm text-fg-muted">
        {picks.looked} at {timeLabel(made)}. {picks.text}
      </p>
    ) : null;
  }
  if (!picks.jobs.length) return null;
  // When all of them are new, the sentence above them says so.
  const mixed = picks.jobs.some((pick) => !pick.new);
  return (
    <Section
      id="daily-picks"
      title={today ? "Picked for you today" : "Picked for you yesterday"}
      description={picks.text}
      link={{ href: `/agent/${picks.chat_id}`, label: "Ask about these" }}
    >
      <ul className="space-y-3">
        {picks.jobs.map(({ job, note, new: isNew }) => (
          <JobCard key={job.id} job={job} note={note} isNew={mixed && isNew} />
        ))}
      </ul>
    </Section>
  );
}
