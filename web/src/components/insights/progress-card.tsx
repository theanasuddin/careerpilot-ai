import Link from "next/link";

import { Card, CardHeader } from "@/components/ui/card";
import type { Progress } from "@/lib/api/client";
import { days, jobsCount } from "@/lib/insights";

import { BarRow } from "./bar-row";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** How far applications got, and how long employers take to answer. */
export function ProgressCard({ progress }: { progress: Progress }) {
  const { saved, applied, interviews, offers, answered, usual_days, waiting, longest } = progress;
  const steps = [
    { name: "Saved", value: saved },
    { name: "Applied", value: applied },
    { name: "Interview", value: interviews },
    { name: "Offer", value: offers },
  ];
  return (
    <Card aria-labelledby="progress-title" className="xl:col-span-2">
      <CardHeader
        id="progress-title"
        title="How your applications are going"
        description={saved ? "How many of the jobs you saved got this far." : undefined}
        alone={!saved}
      />
      {saved ? (
        <div className="grid gap-x-12 gap-y-6 xl:grid-cols-2">
          <ul>
            {steps.map(({ name, value }) => (
              <BarRow key={name} name={name} value={value} most={saved} says={jobsCount(value)} />
            ))}
          </ul>
          <div className="space-y-3 text-sm leading-relaxed text-fg-muted xl:py-2">
            {applied === 0 ? (
              <p>
                Nothing sent yet. Once you&apos;ve applied somewhere, this shows how long employers take
                to answer you.
              </p>
            ) : null}
            {usual_days !== null ? (
              <p>
                <span className="text-fg">
                  {answered === 1
                    ? `The one employer that has answered took ${days(usual_days)}.`
                    : `Employers usually took ${days(usual_days)} to answer you.`}
                </span>{" "}
                {answered > 1 ? `That's the middle of ${answered} answers.` : null}
              </p>
            ) : applied > 0 ? (
              <p>Nobody has answered yet.</p>
            ) : null}
            {longest ? (
              <p>
                {waiting === 1 ? "One application is" : `${waiting} applications are`} waiting for an answer. The
                longest wait is {days(longest.days)}, for{" "}
                <Link href={`/applications/${longest.application_id}`} className={linkClasses}>
                  {longest.title} at {longest.employer}
                </Link>
                .
              </p>
            ) : null}
            <p>
              <Link href="/applications" className={linkClasses}>
                Open your board
              </Link>
            </p>
          </div>
        </div>
      ) : (
        <p className="mt-2 text-sm leading-relaxed text-fg-muted">
          <Link href="/jobs" className={linkClasses}>
            Save a job you like
          </Link>{" "}
          and it goes on your board. From there this page counts how far your applications get, and how
          long employers take to answer.
        </p>
      )}
    </Card>
  );
}
