"use client";

import { ChevronRight, LoaderCircle, MessageSquareText } from "lucide-react";
import { useId } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { FieldError } from "@/components/ui/field";
import type { Explanation, Job } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useExplainMatch } from "@/lib/api/queries";
import { postedPhrase } from "@/lib/jobs";

type Point = Explanation["points"][number];
type SourceLine = Point["ad"][number];

const GROUPS: { kind: Point["kind"]; title: string }[] = [
  { kind: "fit", title: "Why it fits" },
  { kind: "gap", title: "What's missing" },
  { kind: "lead", title: "Put this first when you apply" },
];

function Sources({ from, lines }: { from: string; lines: SourceLine[] }) {
  if (!lines.length) return null;
  return (
    <div className="space-y-1">
      <dt className="text-xs font-medium text-fg">{from}</dt>
      {lines.map((line) => (
        <dd key={`${line.where}-${line.text}`} className="text-xs leading-relaxed text-fg-muted [overflow-wrap:anywhere]">
          &ldquo;{line.text}&rdquo;{line.where ? <span className="text-fg-muted">, {line.where}</span> : null}
        </dd>
      ))}
    </div>
  );
}

function PointItem({ point }: { point: Point }) {
  const count = point.ad.length + point.profile.length;
  const { they, you } = point;
  // A tip for the application is short. The lines under it say why it matters.
  const [first, second] = { fit: [you, they], gap: [they, you], lead: [you] }[point.kind];
  return (
    <li className="space-y-1">
      <p className="text-sm leading-relaxed text-fg">{first}</p>
      {second ? <p className="text-sm leading-relaxed text-fg-muted">{second}</p> : null}
      <details className="group">
        <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-xs text-fg-muted transition-colors hover:text-fg [&::-webkit-details-marker]:hidden">
          <ChevronRight className="size-3 transition-transform group-open:rotate-90" aria-hidden="true" />
          Based on {count === 1 ? "one line" : `${count} lines`}
        </summary>
        <dl className="mt-2 space-y-2.5 border-l border-line pl-3">
          <Sources from="In the ad" lines={point.ad} />
          <Sources from="On your profile" lines={point.profile} />
        </dl>
      </details>
    </li>
  );
}

/** The match in a model's words. Only made when someone asks, because the free models have a
 * daily limit. */
export function ExplanationCard({ job }: { job: Job }) {
  const id = useId();
  const explain = useExplainMatch(job.id);
  const { explanation } = job;
  if (!job.match) return null;

  if (!explanation) {
    return (
      <Card aria-labelledby={id} className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div className="max-w-prose space-y-1">
            <h2 id={id} className="text-lg font-semibold leading-tight text-fg">
              This match in words
            </h2>
            <p className="text-sm text-fg-muted">
              A language model can say why it fits, what&apos;s missing and what to put first when you apply.
            </p>
          </div>
          <Button variant="secondary" onClick={() => explain.mutate()} disabled={explain.isPending}>
            {explain.isPending ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : (
              <MessageSquareText aria-hidden="true" />
            )}
            {explain.isPending ? "Reading both" : "Explain this match"}
          </Button>
        </div>
        <FieldError>{messageOf(explain.error)}</FieldError>
      </Card>
    );
  }

  return (
    <Card aria-labelledby={id}>
      <CardHeader id={id} title="This match in words" />
      <div className="space-y-6">
        {GROUPS.map(({ kind, title }) => {
          const points = explanation.points.filter((point) => point.kind === kind);
          if (!points.length) return null;
          return (
            <section key={kind} className="space-y-2.5">
              <h3 className="text-sm font-semibold text-fg">{title}</h3>
              <ul className="max-w-prose space-y-4">
                {points.map((point) => (
                  <PointItem key={point.they + point.you} point={point} />
                ))}
              </ul>
            </section>
          );
        })}
      </div>
      <p className="mt-6 text-xs leading-relaxed text-fg-muted">
        Written by {explanation.made_by} {postedPhrase(explanation.made_at)}. CareerPilot checks every
        sentence against its lines and leaves out what they don&apos;t say, but read them with care all
        the same.
      </p>
    </Card>
  );
}
