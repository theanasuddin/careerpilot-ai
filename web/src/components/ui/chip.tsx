import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/** A small muted label, like the technology chips on the portfolio. */
export function Chip({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md bg-line/50 px-2 py-0.5 text-xs text-fg-muted",
        className,
      )}
    >
      {children}
    </span>
  );
}
