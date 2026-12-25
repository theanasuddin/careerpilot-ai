import { cn } from "@/lib/cn";

/** Land that rises out of the sea, and somebody who lands on it, in the portfolio's red. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-7", className)} aria-hidden="true">
      <path
        d="M2.5 24.5 C10 24.5 10.5 15 16 15 C21.5 15 22 24.5 29.5 24.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.8"
        strokeLinecap="round"
      />
      <circle cx="16" cy="8" r="3.6" fill="#FF2D2D" />
    </svg>
  );
}
