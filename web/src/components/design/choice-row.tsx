"use client";

import { useId, type ComponentProps, type ReactNode } from "react";

import { Segmented } from "@/components/ui/segmented";

/** A setting with a few short options beside its name. */
export function ChoiceRow<T extends string>({
  label,
  hint,
  ...props
}: Omit<ComponentProps<typeof Segmented<T>>, "label" | "labelledBy"> & { label: string; hint?: ReactNode }) {
  const id = useId();
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
      <div className="min-w-0 flex-1 basis-40 space-y-1">
        <p id={id} className="text-sm font-medium text-fg">
          {label}
        </p>
        {hint ? <p className="text-xs leading-relaxed text-fg-muted">{hint}</p> : null}
      </div>
      <Segmented labelledBy={id} {...props} />
    </div>
  );
}
