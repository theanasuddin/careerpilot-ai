"use client";

import Link from "next/link";

import { Chip } from "@/components/ui/chip";
import type { Application } from "@/lib/api/client";
import { isGoodNews, isoDay, pastLabel, whereLabel } from "@/lib/applications";

import type { Move } from "./board";
import { MoveMenu } from "./move-menu";

/** What came of the ones that are over, the latest first. */
export function ClosedList({ applications, onMove }: { applications: Application[]; onMove: Move }) {
  return (
    <ul className="divide-y divide-line rounded-xl bg-surface/50 px-4 ring-1 ring-line">
      {applications.map((application) => (
        <li key={application.id} className="group relative flex items-center gap-x-4 gap-y-1 py-3 max-sm:flex-wrap">
          <div className="min-w-0 flex-1 max-sm:basis-full max-sm:pr-8">
            <h3 className="text-sm font-medium text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
              <Link
                href={`/applications/${application.id}`}
                className="outline-none after:absolute after:inset-0 after:rounded-lg focus-visible:after:outline-2 focus-visible:after:outline-hue"
              >
                {application.job.title}
              </Link>
            </h3>
            <p className="text-xs text-fg-muted">
              {application.job.company.name}
              {application.job.made_up ? ", made up for the demo" : null}
            </p>
          </div>
          <Chip tone={isGoodNews(application) ? "success" : "muted"}>{whereLabel(application)}</Chip>
          <span className="text-xs text-fg-muted sm:w-28 sm:text-right">
            {pastLabel(isoDay(new Date(application.moved_at)))}
          </span>
          <div className="relative z-10 max-sm:absolute max-sm:right-0 max-sm:top-2.5">
            <MoveMenu application={application} onMove={(stage, outcome) => onMove(application, stage, outcome)} />
          </div>
        </li>
      ))}
    </ul>
  );
}
