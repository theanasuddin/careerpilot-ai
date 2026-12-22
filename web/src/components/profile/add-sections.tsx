"use client";

import { Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { KINDS, type ItemKind } from "@/lib/profile";

/** Buttons for the sections that would otherwise stand empty, such as publications. */
export function AddSections({ kinds, onAdd }: { kinds: ItemKind[]; onAdd: (kind: ItemKind) => void }) {
  if (!kinds.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-dashed border-line p-4 md:px-6">
      <p className="mr-1 text-sm text-fg-muted">Also add</p>
      {kinds.map((kind) => (
        <Button key={kind} variant="secondary" size="sm" onClick={() => onAdd(kind)}>
          <Plus aria-hidden="true" />
          {KINDS[kind].heading}
        </Button>
      ))}
    </div>
  );
}
