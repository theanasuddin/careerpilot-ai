"use client";

import Link from "next/link";

import { useApplications } from "@/lib/api/applications";
import { comingUp, dayLabel, daysUntil } from "@/lib/applications";
import { cn } from "@/lib/cn";

import { Section } from "./section";

const DAYS = 7;
const MOST = 5;

export function useComingUp() {
  const { data } = useApplications();
  return comingUp(data?.items ?? [], DAYS);
}

/** The interviews of this week, what someone planned to do about their applications, what they
 * missed, and which of the jobs they saved close soon. */
export function ComingUp() {
  const planned = useComingUp();
  if (!planned.length) return null;
  return (
    <Section
      id="coming-up"
      title="Coming up"
      link={{ href: "/applications", label: planned.length > MOST ? `See all ${planned.length}` : "Go to your board" }}
    >
      <ul className="divide-y divide-line rounded-xl bg-surface/50 px-4 ring-1 ring-line md:px-5">
        {planned.slice(0, MOST).map(({ application: { id, job }, kind, on, text }) => (
          <li key={`${id}-${kind}`} className="group relative flex gap-x-6 gap-y-0.5 py-3 text-sm max-sm:flex-col">
            <span className={cn("shrink-0 font-medium sm:w-24", daysUntil(on) < 0 ? "text-warning" : "text-fg")}>
              {dayLabel(on)}
            </span>
            <div className="min-w-0 space-y-0.5 [overflow-wrap:anywhere]">
              <h3 className="text-fg group-hover:text-accent-text">
                <Link
                  href={kind === "interview" ? `/applications/${id}/interview` : `/applications/${id}`}
                  className="outline-none after:absolute after:inset-0 after:rounded-lg focus-visible:after:outline-2 focus-visible:after:outline-hue"
                >
                  {text}
                </Link>
              </h3>
              <p className="text-xs text-fg-muted">
                {job.title}, {job.company.name}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </Section>
  );
}
