import { cn } from "@/lib/cn";

const vertical =
  "absolute -inset-y-8 w-px bg-hue/50 [mask-image:linear-gradient(to_top,transparent,white_4rem,white_calc(100%-4rem),transparent)]";
const horizontal =
  "absolute -inset-x-8 h-px bg-hue/50 [mask-image:linear-gradient(to_left,transparent,white_4rem,white_calc(100%-4rem),transparent)]";

/**
 * Thin red lines that run past each corner and fade out, the frame around the portrait
 * on the portfolio. Place it inside a relatively positioned element.
 */
export function HairlineFrame({ className }: { className?: string }) {
  return (
    <div className={cn("pointer-events-none absolute -inset-2", className)} aria-hidden="true">
      <div className={cn(vertical, "right-0")} />
      <div className={cn(vertical, "left-0")} />
      <div className={cn(horizontal, "bottom-0")} />
      <div className={cn(horizontal, "top-0")} />
    </div>
  );
}
