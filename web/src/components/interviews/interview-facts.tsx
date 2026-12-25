"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { CalendarDays, CalendarPlus, Ellipsis, LoaderCircle, MapPin, Phone, StickyNote, Users, Video } from "lucide-react";
import { useState, type ReactNode } from "react";

import { ExternalLink } from "@/components/jobs/send-it";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { Problem } from "@/components/ui/problem";
import { useClientValue } from "@/components/ui/use-client-value";
import type { Application, Interview } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useCalendarFile, useRemoveInterview } from "@/lib/api/interviews";
import { cn } from "@/lib/cn";
import { googleCalendarUrl, inDays, isLink, KIND_LABELS, mapUrl, placeName, whenLabel } from "@/lib/interviews";

import { InterviewDialog } from "./interview-form";

function Fact({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <li className="flex items-start gap-2.5 [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0">
      {icon}
      <span className="min-w-0 [overflow-wrap:anywhere]">{children}</span>
    </li>
  );
}

/** When it is, where, with whom, and what they said about it. */
export function InterviewFacts({ interview, className }: { interview: Interview; className?: string }) {
  const { on, kind, place, people, notes, over } = interview;
  const togo = over ? null : inDays(on);
  const where = [kind ? KIND_LABELS[kind] : null, place ? placeName(place) : null].filter(Boolean).join(", ");
  const Where = kind === "phone" ? Phone : kind === "video" || (place && isLink(place)) ? Video : MapPin;
  return (
    <ul className={cn("space-y-2 text-sm leading-relaxed text-fg-muted", className)}>
      <Fact icon={<CalendarDays aria-hidden="true" />}>
        <span className="font-medium text-fg">{whenLabel(interview)}</span>
        {togo ? <span>, {togo}</span> : null}
      </Fact>
      {where ? <Fact icon={<Where aria-hidden="true" />}>{where}</Fact> : null}
      {people.length ? <Fact icon={<Users aria-hidden="true" />}>{people.join("; ")}</Fact> : null}
      {notes ? (
        <Fact icon={<StickyNote aria-hidden="true" />}>
          <span className="whitespace-pre-line">{notes}</span>
        </Fact>
      ) : null}
    </ul>
  );
}

/** Where to go for it: to the call, or to a map. */
export function WayThere({ interview: { kind, place } }: { interview: Interview }) {
  if (!place) return null;
  if (isLink(place)) {
    return (
      <ExternalLink href={place} variant="secondary">
        Open {placeName(place)}
      </ExternalLink>
    );
  }
  return kind === "on_site" ? (
    <ExternalLink href={mapUrl(place)} variant="secondary">
      Show it on a map
    </ExternalLink>
  ) : null;
}

const ownTimezone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;
const ownOrigin = () => window.location.origin;

/** Puts it in a calendar. */
export function CalendarButton({ application, interview }: { application: Application; interview: Interview }) {
  const file = useCalendarFile();
  const timezone = useClientValue(ownTimezone, null);
  const origin = useClientValue(ownOrigin, "");
  const company = application.job.company.name;
  const page = `${origin}/applications/${application.id}/interview`;
  return (
    <>
      <DropdownMenu.Root modal={false}>
        <DropdownMenu.Trigger asChild>
          <Button variant="secondary" disabled={file.isPending}>
            {file.isPending ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : (
              <CalendarPlus aria-hidden="true" />
            )}
            Add to calendar
          </Button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="start" sideOffset={4} className={menuContentClasses}>
            {timezone ? (
              <DropdownMenu.Item asChild className={menuItemClasses}>
                <a
                  href={googleCalendarUrl(interview, { company, timezone, page })}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Google Calendar <span className="sr-only">(opens in a new tab)</span>
                </a>
              </DropdownMenu.Item>
            ) : null}
            <DropdownMenu.Item className={menuItemClasses} onSelect={() => file.mutate(interview.id)}>
              A file for any other calendar
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <Problem error={file.error} />
    </>
  );
}

/** Change it, or take it out. */
export function InterviewMenu({ applicationId, interview }: { applicationId: string; interview: Interview }) {
  const [changing, setChanging] = useState(false);
  const [removing, setRemoving] = useState(false);
  const remove = useRemoveInterview();
  return (
    <>
      <DropdownMenu.Root modal={false}>
        <DropdownMenu.Trigger
          aria-label={`Change or remove ${interview.name}`}
          title="Change or remove"
          className="grid size-8 shrink-0 place-items-center rounded-md text-fg-muted transition-colors hover:bg-line/60 hover:text-fg data-[state=open]:bg-line/60 data-[state=open]:text-fg"
        >
          <Ellipsis className="size-4" aria-hidden="true" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} className={menuContentClasses}>
            <DropdownMenu.Item className={menuItemClasses} onSelect={() => setChanging(true)}>
              Change it
            </DropdownMenu.Item>
            <DropdownMenu.Item className={menuItemClasses} onSelect={() => setRemoving(true)}>
              Remove
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <InterviewDialog
        applicationId={applicationId}
        interview={interview}
        open={changing}
        onOpenChange={setChanging}
      />
      <ConfirmDialog
        open={removing}
        onOpenChange={setRemoving}
        title={`Remove ${interview.name}?`}
        description="The questions and your answers stay. Only the day, the place and the people go."
        confirm="Remove"
        pending={remove.isPending}
        error={messageOf(remove.error)}
        onConfirm={() => remove.mutate(interview.id, { onSuccess: () => setRemoving(false) })}
      />
    </>
  );
}
