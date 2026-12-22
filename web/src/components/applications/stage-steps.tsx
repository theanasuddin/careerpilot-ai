"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ChevronDown, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { menuContentClasses } from "@/components/ui/menu";
import { useChangeApplication } from "@/lib/api/applications";
import type { ApplicationDetail } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import {
  isoDay,
  pastPhrase,
  STAGE_LABELS,
  stageBeforeClosing,
  STAGES,
  whereLabel,
  type OpenStage,
} from "@/lib/applications";
import { cn } from "@/lib/cn";

import { AppliedOn } from "./applied-on";
import { OutcomeItems } from "./move-menu";

/** The portfolio's timeline lying down: a dot for each stage, and the red one is now. */
export function StageSteps({ application }: { application: ApplicationDetail }) {
  const change = useChangeApplication();
  const { id, stage } = application;
  const closed = stage === "closed";
  const now = STAGES.indexOf(closed ? stageBeforeClosing(application.events) : (stage as OpenStage));

  return (
    <section aria-label="Where it is" className="space-y-4">
      <ol className="flex">
        {STAGES.map((each, index) => {
          const current = !closed && index === now;
          return (
            <li key={each} className={cn("relative", index < STAGES.length - 1 && "flex-1")}>
              {index < STAGES.length - 1 ? (
                <span
                  className={cn("absolute left-3 right-0 top-[0.3125rem] h-px", index < now ? "bg-fg-muted" : "bg-line")}
                  aria-hidden="true"
                />
              ) : null}
              <button
                type="button"
                aria-current={current ? "step" : undefined}
                disabled={current || change.isPending}
                onClick={() => change.mutate({ id, stage: each })}
                className="group relative flex flex-col items-start gap-2.5 rounded pr-3 text-left"
              >
                <span
                  className={cn(
                    "size-[0.6875rem] rounded-full transition-colors",
                    current
                      ? "bg-hue ring-4 ring-hue/20"
                      : index <= now
                        ? "bg-fg-muted group-hover:bg-fg"
                        : "border-2 border-field bg-fill group-hover:border-fg",
                  )}
                  aria-hidden="true"
                />
                <span
                  className={cn(
                    "text-sm transition-colors",
                    current ? "font-medium text-fg" : "text-fg-muted group-hover:text-fg",
                  )}
                >
                  {STAGE_LABELS[each]}
                </span>
              </button>
            </li>
          );
        })}
      </ol>

      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="space-y-1">
          {closed ? (
            <p className="text-sm text-fg-muted">
              <span className="font-medium text-fg">{whereLabel(application)}</span>, closed{" "}
              {pastPhrase(isoDay(new Date(application.moved_at)))}.
            </p>
          ) : null}
          {stage === "saved" ? (
            <p className="text-sm text-fg-muted">Already sent it? Press Applied.</p>
          ) : (
            <AppliedOn application={application} />
          )}
        </div>
        {closed ? (
          <Button
            variant="secondary"
            size="sm"
            disabled={change.isPending}
            onClick={() => change.mutate({ id, stage: STAGES[now]! })}
          >
            <RotateCcw aria-hidden="true" />
            Open it again
          </Button>
        ) : (
          <DropdownMenu.Root modal={false}>
            <DropdownMenu.Trigger asChild>
              <Button variant="secondary" size="sm" disabled={change.isPending} className="ml-auto">
                Close application
                <ChevronDown aria-hidden="true" />
              </Button>
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content align="end" sideOffset={6} className={menuContentClasses}>
                <OutcomeItems except={null} onPick={(outcome) => change.mutate({ id, stage: "closed", outcome })} />
              </DropdownMenu.Content>
            </DropdownMenu.Portal>
          </DropdownMenu.Root>
        )}
      </div>
      <FieldError>{messageOf(change.error)}</FieldError>
    </section>
  );
}
