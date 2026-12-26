import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

const tones = {
  muted: "bg-line/50 text-fg-muted",
  plain: "bg-line/50 text-fg",
  warning: "bg-warning/10 text-warning",
  success: "bg-success/10 text-success",
};

export const chipClasses = (tone: keyof typeof tones = "muted") =>
  cn("inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs", tones[tone]);

/** A small muted label, like the technology chips on the portfolio. */
export function Chip({
  children,
  tone,
  className,
}: {
  children: ReactNode;
  tone?: keyof typeof tones;
  className?: string;
}) {
  return <span className={cn(chipClasses(tone), className)}>{children}</span>;
}
