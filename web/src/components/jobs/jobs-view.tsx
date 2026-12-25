"use client";

import { Briefcase, LoaderCircle, Plus, Search, SearchX, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button, ButtonLink } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { inputClasses } from "@/components/ui/field";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { addJobHref, isAddress, siteOf } from "@/lib/adding";
import { useJobFilterOptions, useJobs, useMe } from "@/lib/api/queries";
import { useSearches } from "@/lib/api/searches";
import { cn } from "@/lib/cn";
import {
  activeFilterCount,
  filtersToSearch,
  LONGEST_SEARCH,
  minutesAgoLabel,
  NO_FILTERS,
  parseFilters,
  POSTED_OPTIONS,
  SORT_LABELS,
  uniqueJobs,
  type EmploymentType,
  type FinnishChoice,
  type JobFilters,
  type JobKind,
  type JobSort,
  type WorkMode,
} from "@/lib/jobs";
import type { Strength, Verdict } from "@/lib/match";
import { newSinceLabel, suggestName } from "@/lib/searches";

import { JOB_BACK_KEY } from "./back-link";
import { LinkedFilter, MultiFilterMenu, PlacesToggle, SetPlaces, SingleFilterMenu, SortMenu } from "./filter-menu";
import { JobCard } from "./job-card";
import { KeysMenu, useJobKeys, useKeysOn } from "./job-keys";
import { KeepSearch, SearchTabs } from "./saved-searches";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/**
 * The search box keeps its own draft and sends it 300 ms after typing stops. When the address
 * bar changes for another reason (Clear all, the back button), the draft follows it. The address of
 * an ad is nothing to search for, so it offers to add that job instead.
 */
function SearchBox({ value, onCommit }: { value: string; onCommit: (q: string) => void }) {
  const router = useRouter();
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

  const address = isAddress(draft) ? draft.trim() : null;
  const words = draft.trim().slice(0, LONGEST_SEARCH);

  useEffect(() => {
    if (address || words === sent) return;
    const timer = setTimeout(() => {
      setSent(words);
      onCommit(words);
    }, 300);
    return () => clearTimeout(timer);
  }, [address, words, sent, onCommit]);

  function sendNow(next: string) {
    setSent(next);
    onCommit(next);
  }

  useOnLeave(() => {
    if (address) setDraft(sent);
  });

  return (
    <div className="space-y-2">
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
            if (event.key !== "Enter") return;
            if (address) router.push(addJobHref({ link: address }));
            else sendNow(words);
          }}
          // The browser's own cross would stand beside ours.
          className={cn(inputClasses, "h-11 pl-9 pr-9 [&::-webkit-search-cancel-button]:hidden")}
          // Long enough for the address of an ad.
          maxLength={2000}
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
      <p role="status" className="text-sm text-fg-muted empty:hidden">
        {address ? (
          <>
            That&apos;s a link.{" "}
            <Link href={addJobHref({ link: address })} className={linkClasses}>
              Add the job on {siteOf(address)}
            </Link>
          </>
        ) : null}
      </p>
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

/** Shown until there's a profile to compare jobs with. */
function NoScoresNote() {
  return (
    <p className="mb-4 rounded-xl bg-surface/50 px-4 py-3 text-sm leading-relaxed text-fg-muted ring-1 ring-line md:px-5">
      <Link href="/documents" className="font-medium text-accent-text underline-offset-4 hover:underline">
        Upload your CV
      </Link>{" "}
      and every job gets a score for how well it fits you, with the reasons.
    </p>
  );
}

function countLabel(total: number, { filtering, mine }: { filtering: boolean; mine: boolean }): string {
  const noun = `${filtering ? "matching" : "open"} ${total === 1 ? "job" : "jobs"}`;
  return mine ? `${noun} in your places` : noun;
}

export function JobsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const search = params.toString();
  const filters = useMemo(() => parseFilters(new URLSearchParams(search)), [search]);
  const [allFilters, setAllFilters] = useState(false);
  const inDemo = useInDemo();

  const jobs = useJobs(filters);
  // Picking a country looks outside the usual places, so the other choices count those jobs too.
  const options = useJobFilterOptions(filters.places ?? (filters.country.length ? "all" : null));

  useEffect(() => {
    sessionStorage.setItem(JOB_BACK_KEY, `/jobs${search ? `?${search}` : ""}`);
  }, [search]);

  const { data: kept } = useSearches();
  const tabs = useRef<HTMLElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const keysOn = useKeysOn();
  useJobKeys(list, keysOn, () => {
    if (jobs.hasNextPage && !jobs.isFetchingNextPage) void jobs.fetchNextPage();
  });

  const apply = useMemo(
    () => (next: JobFilters) => router.replace(`${pathname}${filtersToSearch(next)}`, { scroll: false }),
    [router, pathname],
  );
  const commitSearch = useMemo(() => (q: string) => apply({ ...filters, q }), [apply, filters]);

  function clearAll() {
    apply({ ...NO_FILTERS, sort: filters.sort === "search" ? null : filters.sort });
  }

  // The newest page has the freshest numbers. Jobs can close, or age out of "Past week",
  // while someone pages through the list.
  const latest = jobs.data?.pages.at(-1);
  const items = uniqueJobs(jobs.data?.pages.flatMap((page) => page.items) ?? []);
  const total = latest?.total ?? 0;
  const scored = latest?.scored ?? true;
  const places = useMe().data?.preferences.locations;
  const mine = (latest?.places ?? "mine") === "mine" && places?.length !== 0;
  const elsewhere = mine ? (latest?.elsewhere ?? 0) : 0;
  const filtering = activeFilterCount(filters) > 0 || filters.q.trim() !== "";
  const facets = options.data;
  // Filters that wait behind "More" until someone uses them. On phones that's more of them.
  const secondInUse = filters.country.length + filters.work_mode.length + filters.finnish.length > 0;
  const thirdInUse =
    filters.employment_type.length + filters.company.length + filters.language.length + filters.feedback.length > 0 ||
    filters.posted_within !== null;
  const sorts: JobSort[] = [...(scored ? (["fit"] as const) : []), "new", ...(filters.q.trim() ? (["search"] as const) : [])];

  const showElsewhere = (
    <Button variant="secondary" size="sm" onClick={() => apply({ ...filters, places: "all" })}>
      Look outside my places too
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Jobs"
        description="Openings from the career sites of employers in Finland and across Europe."
        action={
          <ButtonLink href={addJobHref()} variant="secondary" size="sm">
            <Plus aria-hidden="true" />
            Add a job
          </ButtonLink>
        }
      />

      {kept?.items.length ? <SearchTabs searches={kept.items} filters={filters} tabs={tabs} /> : null}
      <div className="space-y-3">
        <SearchBox value={filters.q} onCommit={commitSearch} />
        <div className="flex flex-wrap items-center gap-2">
          {scored ? (
            <>
              {places?.length === 0 ? (
                <SetPlaces />
              ) : (
                <PlacesToggle
                  pressed={mine}
                  onChange={(pressed) => apply({ ...filters, places: pressed ? "mine" : "all" })}
                />
              )}
              <MultiFilterMenu
                label="Fit"
                options={facets?.fits ?? []}
                value={filters.fit}
                onChange={(fit) => apply({ ...filters, fit: fit as Strength[] })}
              />
            </>
          ) : null}
          {filters.within_reach ? (
            <LinkedFilter onRemove={() => apply({ ...filters, within_reach: false })}>Within your reach</LinkedFilter>
          ) : null}
          {filters.skill.map((name) => (
            <LinkedFilter
              key={name}
              onRemove={() => apply({ ...filters, skill: filters.skill.filter((other) => other !== name) })}
            >
              {`Asks for ${name}`}
            </LinkedFilter>
          ))}
          {filters.new_since ? (
            <LinkedFilter onRemove={() => apply({ ...filters, new_since: null })}>
              {newSinceLabel(filters.new_since)}
            </LinkedFilter>
          ) : null}
          <MultiFilterMenu
            label="Kind of work"
            options={facets?.kinds ?? []}
            value={filters.kind}
            onChange={(kind) => apply({ ...filters, kind: kind as JobKind[] })}
          />
          <div className={cn("contents", !allFilters && !secondInUse && "max-sm:hidden")}>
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
              label="Finnish"
              options={facets?.finnish ?? []}
              value={filters.finnish}
              onChange={(finnish) => apply({ ...filters, finnish: finnish as FinnishChoice[] })}
            />
          </div>
          {allFilters || thirdInUse ? (
            <>
              <MultiFilterMenu
                label="Employer"
                options={facets?.companies ?? []}
                value={filters.company}
                onChange={(company) => apply({ ...filters, company })}
              />
              <SingleFilterMenu
                label="Posted"
                anyLabel="Any time"
                options={POSTED_OPTIONS.map((option) => ({ value: String(option.value), label: option.label }))}
                value={filters.posted_within ? String(filters.posted_within) : null}
                onChange={(value) => apply({ ...filters, posted_within: value ? Number(value) : null })}
              />
              <MultiFilterMenu
                label="Type"
                options={facets?.employment_types ?? []}
                value={filters.employment_type}
                onChange={(type) => apply({ ...filters, employment_type: type as EmploymentType[] })}
              />
              <MultiFilterMenu
                label="Ad language"
                options={facets?.languages ?? []}
                value={filters.language}
                onChange={(language) => apply({ ...filters, language })}
              />
              <MultiFilterMenu
                label="Your verdict"
                options={facets?.feedback ?? []}
                value={filters.feedback}
                onChange={(feedback) => apply({ ...filters, feedback: feedback as Verdict[] })}
              />
            </>
          ) : (
            <Button variant="ghost" size="sm" onClick={() => setAllFilters(true)} className="rounded-full">
              <Plus aria-hidden="true" />
              More
              <span className="sr-only">filters</span>
            </Button>
          )}
          {filtering ? (
            <Button variant="ghost" size="sm" onClick={clearAll} className="rounded-full">
              Clear all
            </Button>
          ) : null}
          {filtering && kept ? (
            <KeepSearch
              filters={filters}
              suggestion={suggestName(filters, facets)}
              searches={kept.items}
              tabs={tabs}
            />
          ) : null}
        </div>
      </div>

      <section aria-labelledby="results" className="mt-8">
        {scored ? null : <NoScoresNote />}
        <div className="mb-3 flex min-h-8 items-center justify-between gap-4">
          <h2 id="results" className="text-sm text-fg-muted" aria-live="polite">
            {jobs.isPending ? (
              "Loading jobs"
            ) : (
              <>
                <span className="font-medium text-fg">{total.toLocaleString("en")}</span>{" "}
                {countLabel(total, { filtering, mine })}
              </>
            )}
          </h2>
          <div className="flex items-center gap-2">
            {jobs.isFetching && !jobs.isPending && !jobs.isFetchingNextPage ? (
              <LoaderCircle className="size-4 animate-spin text-fg-muted" aria-label="Updating" />
            ) : null}
            {latest && items.length ? (
              <>
                <KeysMenu />
                <SortMenu
                  options={sorts.map((value) => ({ value, label: SORT_LABELS[value] }))}
                  value={latest.sort}
                  onChange={(sort) => apply({ ...filters, sort })}
                />
              </>
            ) : null}
          </div>
        </div>

        {jobs.isPending ? (
          <ListSkeleton />
        ) : jobs.error ? (
          <LoadError error={jobs.error} onRetry={() => void jobs.refetch()} />
        ) : items.length === 0 ? (
          filtering || elsewhere ? (
            <EmptyState
              icon={SearchX}
              title={elsewhere ? "No jobs in your places match" : "No jobs match"}
              action={
                <div className="flex flex-wrap gap-2">
                  {elsewhere ? showElsewhere : null}
                  {filtering ? (
                    <Button variant="secondary" size="sm" onClick={clearAll}>
                      Clear search and filters
                    </Button>
                  ) : null}
                </div>
              }
            >
              <p>
                {elsewhere
                  ? `There ${elsewhere === 1 ? "is one job" : `are ${elsewhere.toLocaleString("en")} jobs`} like this in other places.`
                  : "Try fewer filters or other words. Search looks at titles, employers and the ad text."}
              </p>
              {filters.q && !elsewhere && !inDemo ? (
                <p>
                  If you&apos;re after an employer,{" "}
                  <Link href="/settings#employers" className={linkClasses}>
                    add it in Settings
                  </Link>
                  .
                </p>
              ) : null}
            </EmptyState>
          ) : (
            <EmptyState icon={Briefcase} title="No jobs yet">
              <p>
                Landswell reads employers&apos; career sites every few hours. The first jobs show up
                here a few minutes after the first read.
              </p>
            </EmptyState>
          )
        ) : (
          <>
            <ul ref={list} className={cn("space-y-3", jobs.isPlaceholderData && "opacity-60 transition-opacity")}>
              {items.map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  showTurnedDown={filters.feedback.includes("bad")}
                />
              ))}
            </ul>
            <div className="mt-6 flex flex-col items-center gap-3 text-center">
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
              ) : elsewhere ? (
                <>
                  <p className="text-sm text-fg-muted">
                    {elsewhere === 1 ? "One more job is" : `${elsewhere.toLocaleString("en")} more jobs are`}{" "}
                    outside your places.
                  </p>
                  {showElsewhere}
                </>
              ) : null}
            </div>
          </>
        )}
      </section>

      {facets ? (
        <p className="mt-10 border-t border-line pt-4 text-xs leading-relaxed text-fg-muted">
          Landswell reads the career sites of {facets.company_count} employers every four hours.
          {facets.last_refreshed_at ? ` The last read finished ${minutesAgoLabel(facets.last_refreshed_at)}.` : ""}{" "}
          <Link href="/settings#employers" className={linkClasses}>
            {inDemo ? "See them all" : "See them all, or add one"}
          </Link>
        </p>
      ) : null}
    </>
  );
}
