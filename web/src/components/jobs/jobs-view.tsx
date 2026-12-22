"use client";

import { Briefcase, LoaderCircle, Search, SearchX, X } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { inputClasses } from "@/components/ui/field";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useJobFilterOptions, useJobs } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import {
  activeFilterCount,
  filtersToSearch,
  minutesAgoLabel,
  NO_FILTERS,
  parseFilters,
  POSTED_OPTIONS,
  type EmploymentType,
  type FinnishChoice,
  type JobFilters,
  type WorkMode,
} from "@/lib/jobs";

import { AddJobDialog } from "./add-job-dialog";
import { MultiFilterMenu, SingleFilterMenu } from "./filter-menu";
import { JobCard } from "./job-card";

export const JOBS_LIST_KEY = "cp:jobs-list";

/**
 * The search box keeps its own draft and sends it 300 ms after typing stops. When the address
 * bar changes for another reason (Clear all, the back button), the draft follows it.
 */
function SearchBox({ value, onCommit }: { value: string; onCommit: (q: string) => void }) {
  const [draft, setDraft] = useState(value);
  const [seen, setSeen] = useState(value);
  const [sent, setSent] = useState(value);

  if (value !== seen) {
    setSeen(value);
    if (value !== sent) {
      setSent(value);
      setDraft(value);
    }
  }

  useEffect(() => {
    const next = draft.trim();
    if (next === sent) return;
    const timer = setTimeout(() => {
      setSent(next);
      onCommit(next);
    }, 300);
    return () => clearTimeout(timer);
  }, [draft, sent, onCommit]);

  function sendNow(next: string) {
    setSent(next.trim());
    onCommit(next.trim());
  }

  return (
    <div className="relative">
      <Search
        className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-fg-muted"
        aria-hidden="true"
      />
      <input
        type="search"
        aria-label="Search jobs"
        placeholder="Search titles, skills or employers"
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter") sendNow(draft);
        }}
        className={cn(inputClasses, "h-11 pl-9 pr-9")}
        maxLength={200}
      />
      {draft ? (
        <button
          type="button"
          onClick={() => {
            setDraft("");
            sendNow("");
          }}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-fg-muted hover:text-fg"
        >
          <X className="size-4" aria-hidden="true" />
          <span className="sr-only">Clear search</span>
        </button>
      ) : null}
    </div>
  );
}

function ListSkeleton() {
  return (
    <ul className="space-y-3" aria-hidden="true">
      {Array.from({ length: 6 }, (_, index) => (
        <li key={index} className="space-y-3 rounded-xl bg-surface/50 p-4 ring-1 ring-line md:px-5">
          <Skeleton className="h-4 w-2/3" />
          <Skeleton className="h-3 w-1/3" />
          <div className="flex gap-1.5">
            <Skeleton className="h-5 w-16" />
            <Skeleton className="h-5 w-20" />
          </div>
        </li>
      ))}
    </ul>
  );
}

export function JobsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const search = params.toString();
  const filters = useMemo(() => parseFilters(new URLSearchParams(search)), [search]);

  const jobs = useJobs(filters);
  const options = useJobFilterOptions();

  useEffect(() => {
    sessionStorage.setItem(JOBS_LIST_KEY, `/jobs${search ? `?${search}` : ""}`);
  }, [search]);

  const apply = useMemo(
    () => (next: JobFilters) => router.replace(`${pathname}${filtersToSearch(next)}`, { scroll: false }),
    [router, pathname],
  );
  const commitSearch = useMemo(() => (q: string) => apply({ ...filters, q }), [apply, filters]);

  function clearAll() {
    apply(NO_FILTERS);
  }

  const items = jobs.data?.pages.flatMap((page) => page.items) ?? [];
  // The newest page has the freshest count. Jobs can close, or age out of "Past week",
  // while someone pages through the list.
  const total = jobs.data?.pages.at(-1)?.total ?? 0;
  const filtering = activeFilterCount(filters) > 0 || filters.q.trim() !== "";
  const facets = options.data;

  return (
    <>
      <PageHeader
        title="Jobs"
        description="Openings from the career sites of employers in Finland and across Europe."
        action={<AddJobDialog />}
      />

      <div className="space-y-3">
        <SearchBox value={filters.q} onCommit={commitSearch} />
        <div className="flex flex-wrap items-center gap-2">
          <MultiFilterMenu
            label="Country"
            options={facets?.countries ?? []}
            value={filters.country}
            onChange={(country) => apply({ ...filters, country })}
          />
          <MultiFilterMenu
            label="Work mode"
            options={facets?.work_modes ?? []}
            value={filters.work_mode}
            onChange={(work_mode) => apply({ ...filters, work_mode: work_mode as WorkMode[] })}
          />
          <MultiFilterMenu
            label="Type"
            options={facets?.employment_types ?? []}
            value={filters.employment_type}
            onChange={(type) => apply({ ...filters, employment_type: type as EmploymentType[] })}
          />
          <MultiFilterMenu
            label="Finnish"
            options={facets?.finnish ?? []}
            value={filters.finnish}
            onChange={(finnish) => apply({ ...filters, finnish: finnish as FinnishChoice[] })}
          />
          <MultiFilterMenu
            label="Employer"
            options={facets?.companies ?? []}
            value={filters.company}
            onChange={(company) => apply({ ...filters, company })}
          />
          <MultiFilterMenu
            label="Ad language"
            options={facets?.languages ?? []}
            value={filters.language}
            onChange={(language) => apply({ ...filters, language })}
          />
          <SingleFilterMenu
            label="Posted"
            anyLabel="Any time"
            options={POSTED_OPTIONS.map((option) => ({ value: String(option.value), label: option.label }))}
            value={filters.posted_within ? String(filters.posted_within) : null}
            onChange={(value) => apply({ ...filters, posted_within: value ? Number(value) : null })}
          />
          {filtering ? (
            <Button variant="ghost" size="sm" onClick={clearAll} className="rounded-full">
              Clear all
            </Button>
          ) : null}
        </div>
      </div>

      <section aria-labelledby="results" className="mt-8">
        <div className="mb-3 flex items-baseline justify-between gap-4">
          <h2 id="results" className="text-sm text-fg-muted" aria-live="polite">
            {jobs.isPending ? (
              "Loading jobs"
            ) : (
              <>
                <span className="font-medium text-fg">{total.toLocaleString("en")}</span>{" "}
                {filtering ? (total === 1 ? "job matches" : "jobs match") : "open jobs"}
                {filters.q.trim() ? ", best match first" : ", newest first"}
              </>
            )}
          </h2>
          {jobs.isFetching && !jobs.isPending && !jobs.isFetchingNextPage ? (
            <LoaderCircle className="size-4 animate-spin text-fg-muted" aria-label="Updating" />
          ) : null}
        </div>

        {jobs.isPending ? (
          <ListSkeleton />
        ) : jobs.error ? (
          <LoadError error={jobs.error} onRetry={() => void jobs.refetch()} />
        ) : items.length === 0 ? (
          filtering ? (
            <EmptyState
              icon={SearchX}
              title="No jobs match"
              action={
                <Button variant="secondary" size="sm" onClick={clearAll}>
                  Clear search and filters
                </Button>
              }
            >
              <p>Try fewer filters or other words. Search looks at titles, employers and the ad text.</p>
            </EmptyState>
          ) : (
            <EmptyState icon={Briefcase} title="No jobs yet">
              <p>
                CareerPilot reads employers&apos; career sites every few hours. The first jobs show up
                here a few minutes after the first read.
              </p>
            </EmptyState>
          )
        ) : (
          <>
            <ul className={cn("space-y-3", jobs.isPlaceholderData && "opacity-60 transition-opacity")}>
              {items.map((job) => (
                <JobCard key={job.id} job={job} />
              ))}
            </ul>
            <div className="mt-6 flex flex-col items-center gap-3">
              <p className="text-xs text-fg-muted">
                Showing {items.length.toLocaleString("en")} of {total.toLocaleString("en")}
              </p>
              {jobs.hasNextPage ? (
                <Button
                  variant="secondary"
                  onClick={() => void jobs.fetchNextPage()}
                  disabled={jobs.isFetchingNextPage}
                >
                  {jobs.isFetchingNextPage ? (
                    <LoaderCircle className="animate-spin" aria-hidden="true" />
                  ) : null}
                  Show more jobs
                </Button>
              ) : null}
            </div>
          </>
        )}
      </section>

      {facets ? (
        <p className="mt-10 border-t border-line pt-4 text-xs leading-relaxed text-fg-muted">
          CareerPilot reads the career sites of {facets.company_count} employers every four hours.
          {facets.last_refreshed_at ? ` The last read finished ${minutesAgoLabel(facets.last_refreshed_at)}.` : ""}
        </p>
      ) : null}
    </>
  );
}
