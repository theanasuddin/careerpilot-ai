"use client";

import { Search } from "lucide-react";

import { Kbd } from "@/components/ui/kbd";

import { usePalette } from "./palette-context";
import { useShortcutLabel } from "./use-shortcut-label";

export function SearchButton() {
  const { setOpen } = usePalette();
  const shortcut = useShortcutLabel();

  return (
    <button
      type="button"
      onClick={() => setOpen(true)}
      className="flex w-full items-center gap-2 rounded-lg bg-surface px-3 py-2 text-sm text-fg-muted ring-1 ring-inset ring-line transition-colors hover:text-fg hover:ring-hue"
    >
      <Search className="size-4" aria-hidden="true" />
      <span className="flex-1 text-left">Search</span>
      <Kbd>{shortcut}</Kbd>
    </button>
  );
}
