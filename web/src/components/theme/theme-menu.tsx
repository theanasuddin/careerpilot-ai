"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Check, ChevronDown } from "lucide-react";

import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { cn } from "@/lib/cn";
import { THEME_OPTIONS, type ThemePreference } from "@/lib/theme";

import { ThemeIcon } from "./theme-icon";
import { useThemePreference } from "./use-theme-preference";

/** The portfolio's theme dropdown: System, Dark or Light. */
export function ThemeMenu({ className, align = "start" }: { className?: string; align?: "start" | "end" }) {
  const [preference, setPreference] = useThemePreference();
  const current = THEME_OPTIONS.find((option) => option.value === preference) ?? THEME_OPTIONS[0];

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger
        aria-label={`Theme: ${current.label}. Change theme`}
        className={cn(
          "group inline-flex items-center gap-2 rounded-md bg-surface px-3 py-1.5 text-sm font-medium text-fg ring-1 ring-inset ring-line transition-colors hover:ring-hue data-[state=open]:ring-hue",
          className,
        )}
      >
        <ThemeIcon
          preference={preference}
          className="size-4 transition-transform duration-300 group-hover:rotate-45"
        />
        <span className="min-w-[3.25rem] text-left">{current.label}</span>
        <ChevronDown
          className="size-4 text-fg-muted transition-transform duration-200 group-data-[state=open]:-rotate-180"
          aria-hidden="true"
        />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align={align} sideOffset={8} className={menuContentClasses}>
          <DropdownMenu.RadioGroup
            value={preference}
            onValueChange={(value) => setPreference(value as ThemePreference)}
          >
            {THEME_OPTIONS.map((option) => (
              <DropdownMenu.RadioItem
                key={option.value}
                value={option.value}
                className={cn(menuItemClasses, "justify-between data-[state=checked]:font-medium data-[state=checked]:text-accent-text")}
              >
                <span className="inline-flex items-center gap-2">
                  <ThemeIcon preference={option.value} className="size-4" />
                  {option.label}
                </span>
                <DropdownMenu.ItemIndicator>
                  <Check className="size-3.5" aria-hidden="true" />
                </DropdownMenu.ItemIndicator>
              </DropdownMenu.RadioItem>
            ))}
          </DropdownMenu.RadioGroup>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
