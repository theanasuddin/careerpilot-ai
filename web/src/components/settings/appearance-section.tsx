"use client";

import { ThemeIcon } from "@/components/theme/theme-icon";
import { useThemePreference } from "@/components/theme/use-theme-preference";
import { Card, CardHeader } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import { THEME_OPTIONS } from "@/lib/theme";

const OPTIONS = THEME_OPTIONS.map((option) => ({ ...option, icon: <ThemeIcon preference={option.value} /> }));

export function AppearanceSection() {
  const [preference, setPreference] = useThemePreference();

  return (
    <Card id="appearance" aria-labelledby="appearance-title" className="scroll-mt-24">
      <CardHeader
        id="appearance-title"
        title="Appearance"
        description="System follows your device, and switches when your device does."
      />
      <Segmented name="theme" label="Theme" options={OPTIONS} value={preference} onChange={setPreference} />
    </Card>
  );
}
