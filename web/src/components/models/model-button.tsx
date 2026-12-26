"use client";

import { ChevronDown } from "lucide-react";
import { useState } from "react";

import type { WorkKind } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { aboutPick, nameOf } from "@/lib/models";

import { ModelPicker } from "./model-picker";
import { useWork } from "./use-work";

/** Which model does it, small enough to stand beside a button. */
export function ModelButton({ kind, className }: { kind: WorkKind; className?: string }) {
  const [open, setOpen] = useState(false);
  const there = useWork(kind);
  if (!there) return null;
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={cn(
          "inline-flex min-w-0 items-center gap-1 rounded-md px-2 py-1 text-xs text-fg-muted transition-colors hover:text-fg",
          className,
        )}
      >
        <span className="sr-only">Model:</span>{" "}
        <span className="truncate">{nameOf(there.work)}</span>
        <ChevronDown className="size-3.5 shrink-0" aria-hidden="true" />
      </button>
      <ModelPicker kind={kind} choices={there.choices} open={open} onOpenChange={setOpen} />
    </>
  );
}

/** The same as one of the choices in a form. */
export function ModelChoice({ kind, legend }: { kind: WorkKind; legend: string }) {
  const [open, setOpen] = useState(false);
  const there = useWork(kind);
  if (!there) return null;
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium text-fg">{legend}</p>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-hue/10 px-3 py-1.5 text-sm text-fg ring-1 ring-inset ring-hue/60 transition-colors hover:ring-hue"
      >
        <span className="sr-only">{legend}</span>{" "}
        <span className="truncate">{nameOf(there.work)}</span>
        <ChevronDown className="size-3.5 shrink-0 text-accent-text" aria-hidden="true" />
      </button>
      <p className="text-xs leading-relaxed text-fg-muted">
        {aboutPick(there.work)}.{there.work.picked?.own ? " A free model takes over when it can't answer." : ""}
      </p>
      <ModelPicker kind={kind} choices={there.choices} open={open} onOpenChange={setOpen} />
    </div>
  );
}
