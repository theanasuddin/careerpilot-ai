"use client";

import { ArrowDown, ArrowUp } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ClosingChip } from "@/components/jobs/job-card";
import { Chip } from "@/components/ui/chip";
import type { Application } from "@/lib/api/client";
import { inOrder, isGoodNews, pastLabel, STAGES, whereLabel, type Stage } from "@/lib/applications";
import { cn } from "@/lib/cn";
import { STRENGTH_TONES, STRENGTH_WORDS } from "@/lib/match";

import { InterviewLine, NextLine } from "./application-card";
import type { Move } from "./board";
import { MoveMenu } from "./move-menu";

const PLACE: Stage[] = [...STAGES, "closed"];

/** How each column puts the applications in order the first time someone clicks it. */
const ORDERS = {
  job: (list) => list.toSorted((a, b) => a.job.title.localeCompare(b.job.title, "en")),
  stage: (list) => list.toSorted((a, b) => PLACE.indexOf(a.stage) - PLACE.indexOf(b.stage)),
  applied: (list) => list.toSorted((a, b) => (b.applied_on ?? "").localeCompare(a.applied_on ?? "")),
  next: inOrder,
  fit: (list) => list.toSorted((a, b) => (b.job.match?.score ?? -1) - (a.job.match?.score ?? -1)),
} satisfies Record<string, (list: Application[]) => Application[]>;
type Column = keyof typeof ORDERS;

const LABELS: Record<Column, string> = { job: "Job", stage: "Stage", applied: "Applied", next: "Next step", fit: "Fit" };

/** Every application in one table, for those who'd rather read down a list. */
export function ApplicationsTable({ applications, onMove }: { applications: Application[]; onMove: Move }) {
  const [order, setOrder] = useState<{ by: Column; reversed: boolean }>({ by: "next", reversed: false });
  const sorted = ORDERS[order.by](applications);
  const rows = order.reversed ? sorted.toReversed() : sorted;
  const Arrow = order.reversed ? ArrowUp : ArrowDown;

  return (
    <div className="relative overflow-x-auto rounded-xl bg-surface/50 ring-1 ring-line">
      <table className="w-full min-w-3xl text-left text-sm">
        <thead className="border-b border-line text-xs text-fg-muted">
          <tr>
            {(Object.keys(ORDERS) as Column[]).map((column) => {
              const chosen = order.by === column;
              return (
                <th
                  key={column}
                  scope="col"
                  aria-sort={chosen ? (order.reversed ? "descending" : "ascending") : undefined}
                  className="px-4 py-2 font-medium"
                >
                  <button
                    type="button"
                    onClick={() => setOrder({ by: column, reversed: chosen && !order.reversed })}
                    className={cn(
                      "inline-flex items-center gap-1 rounded py-1 transition-colors hover:text-fg",
                      chosen && "text-fg",
                    )}
                  >
                    {LABELS[column]}
                    <Arrow className={cn("size-3", !chosen && "invisible")} aria-hidden="true" />
                  </button>
                </th>
              );
            })}
            <th className="w-12 px-2">
              <span className="sr-only">Move or remove</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((application) => {
            const { job, stage, next, interview, applied_on: appliedOn } = application;
            return (
              <tr key={application.id} className="align-top transition-colors hover:bg-surface">
                <th scope="row" className="max-w-72 px-4 py-3 font-normal">
                  <Link
                    href={`/applications/${application.id}`}
                    className="font-medium text-fg [overflow-wrap:anywhere] hover:text-accent-text"
                  >
                    {job.title}
                  </Link>
                  <p className="text-xs text-fg-muted">
                    {job.company.name}
                    {job.made_up ? ", made up for the demo" : null}
                  </p>
                </th>
                <td className="px-4 py-3">
                  <Chip tone={isGoodNews(application) ? "success" : "muted"}>{whereLabel(application)}</Chip>
                </td>
                <td className="whitespace-nowrap px-4 py-3 text-xs leading-5 text-fg-muted">
                  {appliedOn ? pastLabel(appliedOn) : null}
                </td>
                <td className="max-w-64 space-y-1.5 px-4 py-3">
                  {interview ? <InterviewLine interview={interview} /> : null}
                  {next ? <NextLine next={next} /> : null}
                  {stage === "saved" ? <ClosingChip job={job} /> : null}
                </td>
                <td className="px-4 py-3">
                  {job.match ? (
                    <span
                      title={`${STRENGTH_WORDS[job.match.strength]} match`}
                      className={cn("font-semibold tabular-nums", STRENGTH_TONES[job.match.strength])}
                    >
                      {job.match.score}
                    </span>
                  ) : null}
                </td>
                <td className="px-2 py-2.5">
                  <MoveMenu application={application} onMove={(stage, outcome) => onMove(application, stage, outcome)} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
