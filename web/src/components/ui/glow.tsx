import { cn } from "@/lib/cn";

/** The soft accent glow in the top left corner of the portfolio. */
export function Glow({ className }: { className?: string }) {
  return (
    <div
      className={cn("pointer-events-none absolute inset-x-0 top-0 -z-10 h-80 overflow-hidden", className)}
      aria-hidden="true"
    >
      <div className="absolute left-[20%] top-0 size-[200px] -translate-x-[30%] translate-y-[20%] rounded-full bg-hue/10 blur-[80px] dark:bg-white/5" />
    </div>
  );
}
