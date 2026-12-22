"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { useApplications } from "@/lib/api/applications";
import { comingUp, dayLabel, daysUntil } from "@/lib/applications";
import { cn } from "@/lib/cn";

const DAYS = 7;
const MOST = 5;

/** What someone planned to do about their applications this week, and what they missed. */
export function ComingUp() {
  const { data } = useApplications();
  const planned = comingUp(data?.items ?? [], DAYS);
  if (!planned.length) return null;
  return (
    <section aria-labelledby="coming-up" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <h2 id="coming-up" className="text-lg font-semibold leading-tight text-fg">
          Coming up
        </h2>
        <Link href="/applications" className="group inline-flex items-center gap-1 text-sm font-medium text-accent-text">
          {planned.length > MOST ? `See all ${planned.length}` : "Go to your board"}
          <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
        </Link>
      </div>
      <ul className="divide-y divide-line rounded-xl bg-surface/50 px-4 ring-1 ring-line md:px-5">
        {planned.slice(0, MOST).map(({ id, job, next }) => (
          <li key={id} className="group relative flex gap-x-6 gap-y-0.5 py-3 text-sm max-sm:flex-col">
            <span
              className={cn(
                "shrink-0 font-medium sm:w-24",
                daysUntil(next!.on!) < 0 ? "text-warning" : "text-fg",
              )}
            >
              {dayLabel(next!.on!)}
            </span>
            <div className="min-w-0 space-y-0.5 [overflow-wrap:anywhere]">
              <h3 className="text-fg group-hover:text-accent-text">
                <Link
                  href={`/applications/${id}`}
                  className="outline-none after:absolute after:inset-0 after:rounded-lg focus-visible:after:outline-2 focus-visible:after:outline-hue"
                >
                  {next!.text}
                </Link>
              </h3>
              <p className="text-xs text-fg-muted">
                {job.title}, {job.company.name}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
