import { Monitor, Moon, Sun } from "lucide-react";

import type { ThemePreference } from "@/lib/theme";

export function ThemeIcon({
  preference,
  className,
}: {
  preference: ThemePreference;
  className?: string;
}) {
  const Icon = preference === "dark" ? Moon : preference === "light" ? Sun : Monitor;
  return <Icon className={className} aria-hidden="true" />;
}
