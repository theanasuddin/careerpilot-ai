import Link from "next/link";

import { Card } from "@/components/ui/card";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import type { Breakdown, Job, Match } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { PART_LABELS, STRENGTH_TONES, STRENGTH_WORDS } from "@/lib/match";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** A job's score in a list. */
export function ScoreMark({ match, className }: { match: Match; className?: string }) {
  return (
    <p className={cn("shrink-0 text-right leading-none", STRENGTH_TONES[match.strength], className)}>
      <span className="sr-only">Score </span>
      <span className="block text-2xl font-semibold tabular-nums">{match.score}</span>
      <span className="mt-1 block text-xs">
        <span className="sr-only">, </span>
        {STRENGTH_WORDS[match.strength]}
      </span>
    </p>
  );
}

/** Each part's points, which add up to the score. */
function Parts({ parts }: { parts: Breakdown["parts"] }) {
  return (
    <ul className="space-y-4">
      {parts.map(({ part, value, points, weight, text }) => (
        <li key={part} className="space-y-1.5">
          <p className="flex items-baseline justify-between gap-3 text-sm">
            <span className={cn("font-medium", weight === 0 ? "text-fg-muted" : "text-fg")}>{PART_LABELS[part]}</span>
            <span className="text-xs tabular-nums text-fg-muted">
              {weight === 0 ? (
                "not counted"
              ) : (
                <>
                  <span className="text-sm text-fg">{points}</span> of {weight}
                  <span className="sr-only"> points</span>
                </>
              )}
            </span>
          </p>
          <div className="h-1 overflow-hidden rounded-full bg-line" aria-hidden="true">
            <div
              className={cn("h-full rounded-full", weight === 0 ? "bg-fg/25" : "bg-fg/70")}
              style={{ width: `${Math.round(value * 100)}%` }}
            />
          </div>
          <p className="text-xs leading-relaxed text-fg-muted">{text}</p>
        </li>
      ))}
    </ul>
  );
}

function Limits({ breakdown, score }: { breakdown: Breakdown; score: number }) {
  if (!breakdown.limits.length) return null;
  return (
    <div className="space-y-2 rounded-lg bg-warning/10 px-4 py-3 text-sm leading-relaxed text-fg">
      {breakdown.limits.map((limit) => (
        <p key={limit.name}>{limit.text}</p>
      ))}
      {breakdown.points > score ? (
        <p className="text-xs text-fg-muted">It would score {breakdown.points} otherwise.</p>
      ) : null}
    </div>
  );
}

/** The score in the portfolio's hairline frame, and what it's made of. */
export function ScorePanel({ job }: { job: Job }) {
  const { match, breakdown } = job;
  if (!match || !breakdown) {
    return (
      <Card aria-label="Score">
        <p className="text-sm leading-relaxed text-fg-muted">
          {job.requirements ? (
            <>
              <Link href="/documents" className={linkClasses}>
                Upload your CV
              </Link>{" "}
              to see how well this job fits you, and why.
            </>
          ) : (
            "This ad hasn't been read yet. Its score will be here in a minute or two."
          )}
        </p>
      </Card>
    );
  }
  return (
    <section aria-label="How well it fits you" className="space-y-6">
      <div className="px-6 py-4 xl:px-4">
        <div className="relative flex flex-col items-center gap-1 py-6 text-center">
          <HairlineFrame close />
          <p className={cn("text-6xl font-bold leading-none tracking-tight tabular-nums", STRENGTH_TONES[match.strength])}>
            {match.score}
            <span className="sr-only"> out of 100</span>
          </p>
          <p className={cn("text-sm font-medium", STRENGTH_TONES[match.strength])}>
            {STRENGTH_WORDS[match.strength]} match
          </p>
        </div>
      </div>
      <Limits breakdown={breakdown} score={match.score} />
      <Parts parts={breakdown.parts} />
      <p className="text-xs leading-relaxed text-fg-muted">
        Fixed rules make this score, not a language model.{" "}
        <Link href="/settings#scoring" className={linkClasses}>
          Change what counts
        </Link>
      </p>
    </section>
  );
}
