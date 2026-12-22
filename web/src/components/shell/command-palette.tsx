"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import {
  Check,
  FileUp,
  Languages,
  ListChecks,
  LogOut,
  Scale,
  Search,
  SlidersHorizontal,
  Target,
  ThumbsUp,
} from "lucide-react";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";

import { ThemeIcon } from "@/components/theme/theme-icon";
import { useThemePreference } from "@/components/theme/use-theme-preference";
import { Kbd } from "@/components/ui/kbd";
import { signOut } from "@/lib/auth";
import { THEME_OPTIONS } from "@/lib/theme";

import { MAIN_NAV, SETTINGS_NAV } from "./nav-items";
import { usePalette } from "./palette-context";

const groupClasses =
  "px-1 py-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-fg-muted";

function Item({
  value,
  keywords,
  onSelect,
  children,
}: {
  value: string;
  keywords?: string[];
  onSelect: () => void;
  children: ReactNode;
}) {
  return (
    <Command.Item
      value={value}
      keywords={keywords}
      onSelect={onSelect}
      className="flex cursor-pointer select-none items-center gap-3 rounded-md px-2 py-2 text-sm text-fg data-[selected=true]:bg-accent-fill data-[selected=true]:text-white [&_svg]:size-4 [&_svg]:shrink-0"
    >
      {children}
    </Command.Item>
  );
}

export function CommandPalette() {
  const { open, setOpen } = usePalette();
  const router = useRouter();
  const [theme, setTheme] = useThemePreference();

  function run(action: () => void) {
    setOpen(false);
    action();
  }

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 animate-fade bg-black/40 backdrop-blur-[2px]" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed left-1/2 top-[12vh] z-50 w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 animate-pop overflow-hidden rounded-xl bg-fill shadow-2xl ring-1 ring-line"
        >
          <Dialog.Title className="sr-only">Search pages and actions</Dialog.Title>
          <Command label="Search pages and actions" loop>
            <div className="flex items-center gap-3 border-b border-line px-4">
              <Search className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
              <Command.Input
                placeholder="Search pages and actions"
                className="h-12 w-full bg-transparent text-sm text-fg outline-none placeholder:text-fg-muted"
              />
              <Kbd>Esc</Kbd>
            </div>
            <Command.List className="max-h-[min(24rem,60vh)] overflow-y-auto p-1">
              <Command.Empty className="px-3 py-10 text-center text-sm text-fg-muted">
                Nothing matches that. Try a page name, such as Jobs.
              </Command.Empty>

              <Command.Group heading="Go to" className={groupClasses}>
                {[...MAIN_NAV, SETTINGS_NAV].map((item) => (
                  <Item
                    key={item.href}
                    value={item.label}
                    keywords={item.keywords}
                    onSelect={() => run(() => router.push(item.href))}
                  >
                    <item.icon aria-hidden="true" />
                    {item.label}
                  </Item>
                ))}
              </Command.Group>

              <Command.Group heading="Actions" className={groupClasses}>
                <Item
                  value="See your strong matches"
                  keywords={["best", "score", "fit", "top"]}
                  onSelect={() => run(() => router.push("/jobs?fit=strong"))}
                >
                  <Target aria-hidden="true" />
                  See your strong matches
                </Item>
                <Item
                  value="Upload a CV"
                  keywords={["resume", "pdf", "word", "file"]}
                  onSelect={() => run(() => router.push("/documents"))}
                >
                  <FileUp aria-hidden="true" />
                  Upload a CV
                </Item>
                <Item
                  value="Edit your skills"
                  keywords={["technologies", "tools"]}
                  onSelect={() => run(() => router.push("/profile#skills"))}
                >
                  <ListChecks aria-hidden="true" />
                  Edit your skills
                </Item>
                <Item
                  value="See jobs that don't ask for Finnish"
                  keywords={["english", "language"]}
                  onSelect={() => run(() => router.push("/jobs?finnish=not_asked"))}
                >
                  <Languages aria-hidden="true" />
                  See jobs that don&apos;t ask for Finnish
                </Item>
                <Item
                  value="Edit job preferences"
                  keywords={["titles", "locations", "remote", "seniority"]}
                  onSelect={() => run(() => router.push("/settings#preferences"))}
                >
                  <SlidersHorizontal aria-hidden="true" />
                  Edit job preferences
                </Item>
                <Item
                  value="Change how scores are made"
                  keywords={["weights", "limits", "scoring", "match"]}
                  onSelect={() => run(() => router.push("/settings#scoring"))}
                >
                  <Scale aria-hidden="true" />
                  Change how scores are made
                </Item>
                <Item
                  value="Rate 40 jobs"
                  keywords={["check", "scores", "evaluate", "measure"]}
                  onSelect={() => run(() => router.push("/jobs/rate"))}
                >
                  <ThumbsUp aria-hidden="true" />
                  Rate 40 jobs
                </Item>
              </Command.Group>

              <Command.Group heading="Theme" className={groupClasses}>
                {THEME_OPTIONS.map((option) => (
                  <Item
                    key={option.value}
                    value={`${option.label} theme`}
                    keywords={["appearance", "mode", "colour", "color"]}
                    onSelect={() => run(() => setTheme(option.value))}
                  >
                    <ThemeIcon preference={option.value} />
                    <span className="flex-1">Use {option.label.toLowerCase()} theme</span>
                    {theme === option.value ? <Check aria-label="Current theme" /> : null}
                  </Item>
                ))}
              </Command.Group>

              <Command.Group heading="Account" className={groupClasses}>
                <Item value="Sign out" keywords={["log out", "logout"]} onSelect={() => run(() => void signOut())}>
                  <LogOut aria-hidden="true" />
                  Sign out
                </Item>
              </Command.Group>
            </Command.List>
            <div className="flex items-center gap-4 border-t border-line px-4 py-2 text-xs text-fg-muted">
              <span className="inline-flex items-center gap-1.5">
                <Kbd>↑</Kbd>
                <Kbd>↓</Kbd> to move
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Kbd>Enter</Kbd> to open
              </span>
            </div>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
