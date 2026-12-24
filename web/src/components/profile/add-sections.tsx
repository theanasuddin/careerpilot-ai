"use client";

import { Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { headingsToAdd } from "@/lib/own-sections";
import { KIND_ORDER, KINDS, mostEntries, type ListKind } from "@/lib/profile";

/**
 * Buttons for the lists that would otherwise stand empty, such as publications, and for what people
 * often have under a heading of their own.
 */
export function AddSections({
  shown,
  own,
  onAdd,
}: {
  /** The lists that are on the page already. */
  shown: ListKind[];
  /** The headings of their own that are there. */
  own: string[];
  onAdd: (kind: ListKind, heading?: string) => void;
}) {
  const lists = KIND_ORDER.filter((kind) => !shown.includes(kind));
  const headings = own.length < mostEntries("own") ? headingsToAdd(own) : [];
  // The list of their own sections has a button for others.
  const others = !shown.includes("own");
  if (!lists.length && !headings.length && !others) return null;

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-dashed border-line p-4 md:px-6">
      <p className="mr-1 text-sm text-fg-muted">Also add</p>
      {lists.map((kind) => (
        <AddButton key={kind} label={KINDS[kind].heading} onClick={() => onAdd(kind)} />
      ))}
      {headings.map((heading) => (
        <AddButton key={heading} label={heading} onClick={() => onAdd("own", heading)} />
      ))}
      {others ? <AddButton label="Another section" onClick={() => onAdd("own")} /> : null}
    </div>
  );
}

function AddButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <Button variant="secondary" size="sm" onClick={onClick}>
      <Plus aria-hidden="true" />
      {label}
    </Button>
  );
}
