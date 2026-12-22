"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Ellipsis } from "lucide-react";
import { useState, type ReactNode } from "react";

import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import type { Application } from "@/lib/api/client";
import { OUTCOME_LABELS, OUTCOMES, STAGE_LABELS, STAGES, type Outcome, type Stage } from "@/lib/applications";
import { cn } from "@/lib/cn";

import { RemoveDialog } from "./remove-dialog";

const headingClasses = "px-3 pb-1 pt-2 text-xs text-fg-muted";

/** The ways to close an application. */
export function OutcomeItems({ except, onPick }: { except: Outcome | null; onPick: (outcome: Outcome) => void }) {
  return OUTCOMES.filter((outcome) => outcome !== except).map((outcome) => (
    <DropdownMenu.Item key={outcome} className={menuItemClasses} onSelect={() => onPick(outcome)}>
      {OUTCOME_LABELS[outcome]}
    </DropdownMenu.Item>
  ));
}

/** Everything that can be done with a card, for those who don't drag it. */
export function MoveMenu({
  application,
  onMove,
}: {
  application: Application;
  onMove: (stage: Stage, outcome: Outcome | null) => void;
}) {
  const [removing, setRemoving] = useState(false);
  const { stage, outcome, job } = application;
  const heading = (text: ReactNode) => <DropdownMenu.Label className={headingClasses}>{text}</DropdownMenu.Label>;
  return (
    <>
      <DropdownMenu.Root modal={false}>
        <DropdownMenu.Trigger
          aria-label={`Move or remove ${job.title}`}
          title="Move or remove"
          className="grid size-7 place-items-center rounded-md text-fg-muted transition-colors hover:bg-line/60 hover:text-fg data-[state=open]:bg-line/60 data-[state=open]:text-fg"
        >
          <Ellipsis className="size-4" aria-hidden="true" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} className={cn(menuContentClasses, "min-w-48")}>
            <DropdownMenu.Group>
              {heading(stage === "closed" ? "Open it again" : "Move to")}
              {STAGES.filter((other) => other !== stage).map((other) => (
                <DropdownMenu.Item key={other} className={menuItemClasses} onSelect={() => onMove(other, null)}>
                  {STAGE_LABELS[other]}
                </DropdownMenu.Item>
              ))}
            </DropdownMenu.Group>
            <DropdownMenu.Separator className="my-1 h-px bg-line" />
            <DropdownMenu.Group>
              {heading(stage === "closed" ? "It ended another way" : "Close it")}
              <OutcomeItems except={outcome} onPick={(picked) => onMove("closed", picked)} />
            </DropdownMenu.Group>
            <DropdownMenu.Separator className="my-1 h-px bg-line" />
            <DropdownMenu.Item className={menuItemClasses} onSelect={() => setRemoving(true)}>
              Remove
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <RemoveDialog application={application} open={removing} onOpenChange={setRemoving} />
    </>
  );
}
