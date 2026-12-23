import { cn } from "@/lib/cn";

/** A compass needle pointing up and to the right, in the portfolio's red. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-7", className)} aria-hidden="true">
      <circle cx="16" cy="16" r="14" fill="none" stroke="currentColor" strokeOpacity="0.25" strokeWidth="1.5" />
      <path d="M24 8 L18.2 18.2 L8 24 L13.8 13.8 Z" fill="#FF2D2D" />
      <circle cx="16" cy="16" r="1.6" fill="currentColor" />
    </svg>
  );
}
