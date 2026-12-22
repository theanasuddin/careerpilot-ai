import { cn } from "@/lib/cn";

/** The pulsing green dot from the portfolio. Something is at work. */
export function PulseDot({ className }: { className?: string }) {
  return (
    <span className={cn("flex shrink-0", className ?? "relative size-2")} aria-hidden="true">
      <span className="absolute size-full animate-ping rounded-full bg-success opacity-60" />
      <span className="relative size-full rounded-full bg-success" />
    </span>
  );
}
