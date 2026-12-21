"use client";

import { ThemeIcon } from "@/components/theme/theme-icon";
import { useThemePreference } from "@/components/theme/use-theme-preference";
import { Card, CardHeader } from "@/components/ui/card";
import { cn } from "@/lib/cn";
import { THEME_OPTIONS, type ThemePreference } from "@/lib/theme";

export function AppearanceSection() {
  const [preference, setPreference] = useThemePreference();

  return (
    <Card id="appearance" aria-labelledby="appearance-title" className="scroll-mt-24">
      <CardHeader
        id="appearance-title"
        title="Appearance"
        description="System follows your device, and switches when your device does."
      />
      <fieldset>
        <legend className="sr-only">Theme</legend>
        <div className="inline-flex rounded-lg bg-fill p-1 ring-1 ring-line">
          {THEME_OPTIONS.map((option) => {
            const checked = option.value === preference;
            return (
              <label
                key={option.value}
                className={cn(
                  "inline-flex cursor-pointer items-center gap-2 rounded-md px-3 py-1.5 text-sm transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-hue",
                  checked ? "bg-surface font-medium text-fg ring-1 ring-line" : "text-fg-muted hover:text-fg",
                )}
              >
                <input
                  type="radio"
                  name="theme"
                  value={option.value}
                  checked={checked}
                  onChange={() => setPreference(option.value as ThemePreference)}
                  className="sr-only"
                />
                <ThemeIcon preference={option.value} className={cn("size-4", checked && "text-accent-text")} />
                {option.label}
              </label>
            );
          })}
        </div>
      </fieldset>
    </Card>
  );
}
