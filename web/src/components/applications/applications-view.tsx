"use client";

import { ChevronRight, SquareKanban, Table2, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { AddJobDialog } from "@/components/jobs/add-job-dialog";
import { ButtonLink } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { FieldError } from "@/components/ui/field";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useApplications, useChangeApplication } from "@/lib/api/applications";
import type { Application, ApplicationInput } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { STAGE_LABELS, STAGES, whereLabel, type Stage } from "@/lib/applications";
import { cn } from "@/lib/cn";

import { ApplicationsTable } from "./applications-table";
import { Board, type Move } from "./board";
import { ClosedList } from "./closed-list";

const TABS: Stage[] = [...STAGES, "closed"];
const VIEWS = [
  { value: "board", label: "Board", icon: SquareKanban },
  { value: "table", label: "Table", icon: Table2 },
] as const;
type View = (typeof VIEWS)[number]["value"];

/** How long a move can be taken back from the note at the bottom. */
const UNDO_MS = 8_000;

/** What puts an application back where it was. A move can also set the day and clear the next step. */
function asItWas({ id, stage, outcome, applied_on, next }: Application): ApplicationInput & { id: string } {
  return {
    id,
    stage,
    outcome,
    // The API keeps these to itself where they don't show, so null doesn't mean there's none.
    ...(stage === "saved" ? {} : { applied_on }),
    ...(stage === "closed" ? {} : { next }),
  };
}

/** On phones there's room for one stage at a time. */
function StageTabs({
  applications,
  shown,
  onShow,
}: {
  applications: Application[];
  shown: Stage;
  onShow: (stage: Stage) => void;
}) {
  return (
    <div className="-mx-5 flex gap-2 overflow-x-auto px-5 py-1 md:hidden" role="group" aria-label="Stage">
      {TABS.map((stage) => {
        const count = applications.filter((application) => application.stage === stage).length;
        return (
          <button
            key={stage}
            type="button"
            aria-pressed={shown === stage}
            onClick={() => onShow(stage)}
            className={cn(
              "inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-sm ring-1 ring-inset transition-colors",
              shown === stage ? "bg-hue/10 text-fg ring-hue/60" : "bg-surface text-fg-muted ring-line",
            )}
          >
            {STAGE_LABELS[stage]}
            {count ? <span className="text-xs tabular-nums opacity-70">{count}</span> : null}
          </button>
        );
      })}
    </div>
  );
}

function ViewSwitch({ view, onChange }: { view: View; onChange: (view: View) => void }) {
  return (
    <div role="group" aria-label="View" className="inline-flex rounded-md p-0.5 ring-1 ring-inset ring-line max-md:hidden">
      {VIEWS.map(({ value, label, icon: Icon }) => (
        <button
          key={value}
          type="button"
          aria-pressed={view === value}
          onClick={() => onChange(value)}
          className={cn(
            "inline-flex h-7 items-center gap-1.5 rounded px-2.5 text-sm transition-colors",
            view === value ? "bg-hue/10 text-fg" : "text-fg-muted hover:text-fg",
          )}
        >
          <Icon className="size-3.5" aria-hidden="true" />
          {label}
        </button>
      ))}
    </div>
  );
}

/** Where a card has just gone, and a way to take that back. */
function MovedNote({ moved, onUndo, onClose }: { moved: Application; onUndo: () => void; onClose: () => void }) {
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-6 z-40 flex justify-center px-5 lg:left-64">
      <div className="pointer-events-auto flex max-w-lg animate-pop items-center gap-4 rounded-lg bg-fill py-2 pl-4 pr-2 text-sm shadow-2xl ring-1 ring-line">
        <p role="status" className="min-w-0 text-fg-muted">
          <span className="font-medium text-fg">{moved.job.title}</span> is under{" "}
          <span className="text-fg">{whereLabel(moved)}</span> now.
        </p>
        <button
          type="button"
          onClick={onUndo}
          className="shrink-0 font-medium text-accent-text underline-offset-4 hover:underline"
        >
          Undo
        </button>
        <button
          type="button"
          onClick={onClose}
          className="grid size-7 shrink-0 place-items-center rounded-md text-fg-muted hover:bg-surface hover:text-fg"
        >
          <X className="size-4" aria-hidden="true" />
          <span className="sr-only">Close</span>
        </button>
      </div>
    </div>
  );
}

function BoardSkeleton() {
  return (
    <div className="grid gap-3 md:grid-cols-4" aria-hidden="true">
      {STAGES.map((stage, index) => (
        <div key={stage} className={cn("space-y-3 rounded-xl bg-surface/50 p-3 ring-1 ring-line", index && "max-md:hidden")}>
          <Skeleton className="h-4 w-16" />
          {Array.from({ length: Math.max(3 - index, 1) }, (_, card) => (
            <Skeleton key={card} className="h-24 rounded-lg" />
          ))}
        </div>
      ))}
    </div>
  );
}

export function ApplicationsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { data, isPending, error, refetch } = useApplications();
  const change = useChangeApplication();
  // The application as it was before the move, and as it is now.
  const [moved, setMoved] = useState<{ from: Application; to: Application } | null>(null);

  const applications = data?.items ?? [];
  const closed = applications.filter(({ stage }) => stage === "closed");
  const view: View = params.get("view") === "table" ? "table" : "board";
  // Without a choice, phones start with the first stage that has something in it.
  const shown =
    TABS.find((stage) => stage === params.get("stage")) ??
    TABS.find((stage) => applications.some((application) => application.stage === stage)) ??
    "saved";

  function show(name: "view" | "stage", value: string) {
    const next = new URLSearchParams(params);
    next.set(name, value);
    router.replace(`${pathname}?${next}`, { scroll: false });
  }

  const move: Move = (application, stage, outcome) => {
    change.mutate({ id: application.id, stage, outcome });
    setMoved({ from: application, to: { ...application, stage, outcome } });
  };

  useEffect(() => {
    if (!moved) return;
    const timer = setTimeout(() => setMoved(null), UNDO_MS);
    return () => clearTimeout(timer);
  }, [moved]);
  useOnLeave(() => setMoved(null));

  const problem = messageOf(change.error);

  return (
    <div data-wide className="space-y-6">
      <PageHeader
        title="Applications"
        description="Every job you're working on, from saved to offer."
        action={
          <div className="flex items-center gap-3">
            {applications.length ? <ViewSwitch view={view} onChange={(next) => show("view", next)} /> : null}
            <AddJobDialog toBoard />
          </div>
        }
      />

      {isPending ? (
        <BoardSkeleton />
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : !applications.length ? (
        <EmptyState
          icon={SquareKanban}
          title="No applications yet"
          action={
            <ButtonLink href="/jobs" variant="secondary" size="sm">
              Look at the jobs
            </ButtonLink>
          }
        >
          <p>
            Save a job with the bookmark on its card, and it lands here. Then move it along as you apply,
            interview and hear back. You can also{" "}
            <Link href="/agent" className="font-medium text-accent-text underline-offset-4 hover:underline">
              ask the agent
            </Link>{" "}
            for a shortlist, or add a job you found somewhere else.
          </p>
        </EmptyState>
      ) : (
        <>
          <FieldError>{problem}</FieldError>
          <StageTabs applications={applications} shown={shown} onShow={(stage) => show("stage", stage)} />
          {view === "table" ? (
            <div className="max-md:hidden">
              <ApplicationsTable applications={applications} onMove={move} />
            </div>
          ) : null}
          <div className={cn("space-y-6", view === "table" && "md:hidden")}>
            <div>
              <Board applications={applications} shown={shown} onMove={move} />
            </div>
            {closed.length ? (
              <>
                {shown === "closed" ? (
                  <div className="md:hidden">
                    <ClosedList applications={closed} onMove={move} />
                  </div>
                ) : null}
                <details className="group/closed space-y-3 max-md:hidden">
                  <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded text-sm font-medium text-fg [&::-webkit-details-marker]:hidden">
                    <ChevronRight
                      className="size-4 text-fg-muted transition-transform group-open/closed:rotate-90"
                      aria-hidden="true"
                    />
                    Closed
                    <span className="text-xs font-normal tabular-nums text-fg-muted">{closed.length}</span>
                  </summary>
                  <ClosedList applications={closed} onMove={move} />
                </details>
              </>
            ) : shown === "closed" ? (
              <p className="text-sm text-fg-muted md:hidden">
                Nothing here yet. Applications that ended one way or another are kept here.
              </p>
            ) : null}
          </div>
          {moved && !problem ? (
            <MovedNote
              moved={moved.to}
              onUndo={() => {
                change.mutate(asItWas(moved.from));
                setMoved(null);
              }}
              onClose={() => setMoved(null)}
            />
          ) : null}
        </>
      )}
    </div>
  );
}
