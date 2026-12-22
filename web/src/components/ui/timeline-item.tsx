import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

import { PulseDot } from "./pulse-dot";

export type DotKind = "working" | "waiting" | "done" | "off";

const dotClasses = "absolute left-0 top-[0.3125rem] size-[0.6875rem]";

/** A step on a line of time, with its dot. The line goes on to the next step. */
export function TimelineItem({ dot, last, children }: { dot: DotKind; last: boolean; children: ReactNode }) {
  return (
    <li className="relative pb-6 pl-7 last:pb-0">
      {last ? null : <span className="absolute left-[0.3125rem] top-3 h-full w-px bg-line" aria-hidden="true" />}
      {dot === "working" ? (
        <PulseDot className={dotClasses} />
      ) : (
        <span
          className={cn(
            dotClasses,
            "rounded-full",
            dot === "waiting" ? "bg-hue" : dot === "done" ? "bg-fg-muted" : "border-2 border-field bg-fill",
          )}
          aria-hidden="true"
        />
      )}
      {children}
    </li>
  );
}
