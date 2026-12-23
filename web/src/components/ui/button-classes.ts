import { cn } from "@/lib/cn";

// Apart from button.tsx, because the pages for when something breaks come along with every other
// page, and don't need the code behind links.

export type Variant = "primary" | "secondary" | "ghost";
export type Size = "sm" | "md" | "icon";

const base =
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-md font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0";

const variants: Record<Variant, string> = {
  primary:
    "bg-accent-fill text-white shadow-sm hover:bg-accent-fill-hover disabled:bg-line disabled:text-fg-muted disabled:opacity-100 disabled:shadow-none",
  secondary: "bg-surface text-fg ring-1 ring-inset ring-line hover:ring-hue",
  ghost: "text-fg-muted hover:bg-surface hover:text-fg",
};

const sizes: Record<Size, string> = {
  sm: "h-8 px-3 text-sm",
  md: "h-10 px-4 text-sm",
  // Only an icon. Give the button an aria-label.
  icon: "size-8",
};

export function buttonClasses(variant: Variant = "primary", size: Size = "md", className?: string) {
  return cn(base, variants[variant], sizes[size], className);
}
