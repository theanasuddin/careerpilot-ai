import { Check, Clock, PenLine, TriangleAlert, type LucideIcon } from "lucide-react";

import type { Remark, Try } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { REMARK_TITLES, timerLabel } from "@/lib/interviews";

const ICONS: Record<Remark["kind"], { icon: LucideIcon; tone: string }> = {
  works: { icon: Check, tone: "text-success" },
  change: { icon: PenLine, tone: "text-accent-text" },
  fact: { icon: TriangleAlert, tone: "text-warning" },
  time: { icon: Clock, tone: "text-fg-muted" },
};
const ORDER: Remark["kind"][] = ["works", "change", "fact", "time"];

/** What to make of an answer: what to keep, what to change, and how long it is. Never a grade. */
export function Remarks({ remarks }: { remarks: Remark[] }) {
  const sorted = remarks.toSorted((one, other) => ORDER.indexOf(one.kind) - ORDER.indexOf(other.kind));
  return (
    <ul className="space-y-4">
      {sorted.map(({ kind, text, quote }) => {
        const { icon: Icon, tone } = ICONS[kind];
        return (
          <li key={text} className="flex gap-3 text-sm leading-relaxed">
            <Icon className={cn("mt-1 size-4 shrink-0", tone)} aria-hidden="true" />
            <div className="min-w-0 [overflow-wrap:anywhere]">
              <p className="font-medium text-fg">{REMARK_TITLES[kind]}</p>
              {quote ? <p className="text-fg">&ldquo;{quote}&rdquo;</p> : null}
              <p className="text-fg-muted">{text}</p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** Someone's own words, and how long they took to say. */
export function OwnAnswer({ said: { answer, seconds } }: { said: Pick<Try, "answer" | "seconds"> }) {
  return (
    <blockquote className="border-l-2 border-line pl-4 text-sm leading-relaxed text-fg-muted">
      <p className="whitespace-pre-line [overflow-wrap:anywhere]">{answer}</p>
      {seconds ? <p className="mt-1 font-mono text-xs">{timerLabel(seconds)}</p> : null}
    </blockquote>
  );
}
