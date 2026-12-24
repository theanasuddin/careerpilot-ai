"use client";

import { ChevronDown, LoaderCircle, Search } from "lucide-react";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { describedBy, Field, Input } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { countOf } from "@/lib/agent";
import type { Company, EmployerLook, FoundEmployer } from "@/lib/api/client";
import { useAddEmployer, useCompanies, useLookForEmployer } from "@/lib/api/companies";
import { ApiError, messageOf } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import { boardLabel, jobsAtHref, systemName } from "@/lib/employers";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

export function EmployersSection({ inDemo }: { inDemo: boolean }) {
  return (
    <Card id="employers" aria-labelledby="employers-title" className="scroll-mt-24">
      <CardHeader
        id="employers-title"
        title="Employers"
        description={`The jobs come from employers' own job boards, read every four hours. ${
          inDemo ? "With an account you can add others." : "If one is missing, add it."
        }`}
      />
      <div className="space-y-6">
        {inDemo ? null : <AddEmployer />}
        <AllEmployers />
      </div>
    </Card>
  );
}

function AddEmployer() {
  const [what, setWhat] = useState("");
  const look = useLookForEmployer();
  const words = what.trim();
  const error = look.error instanceof ApiError ? (look.error.fields.what ?? look.error.message) : messageOf(look.error);
  const hint = "Its name, or the address of its careers page. Everyone here gets its jobs.";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (words.length > 1 && !look.isPending) look.mutate(words);
  }

  return (
    <div>
      <form onSubmit={submit} noValidate>
        <Field id="employer" label="Add an employer" hint={hint} error={error}>
          <div className="flex gap-2">
            <Input
              id="employer"
              value={what}
              maxLength={500}
              autoComplete="off"
              onChange={(event) => setWhat(event.target.value)}
              {...describedBy("employer", { hint, error })}
            />
            {/* As high as the field beside it. */}
            <Button type="submit" variant="secondary" className="h-auto!" disabled={look.isPending || words.length < 2}>
              {look.isPending ? (
                <LoaderCircle className="animate-spin" aria-hidden="true" />
              ) : (
                <Search aria-hidden="true" />
              )}
              Look for it
            </Button>
          </div>
        </Field>
      </form>
      <div aria-live="polite">
        {look.data && !look.isPending ? (
          // Every look starts anew, also when it finds the same employer again.
          <WhatWasFound key={look.submittedAt} what={look.variables} look={look.data} />
        ) : null}
      </div>
    </div>
  );
}

function WhatWasFound({ what, look: { known, found } }: { what: string; look: EmployerLook }) {
  if (!known.length && !found.length) {
    return (
      <p className="mt-5 max-w-prose break-words text-sm leading-relaxed text-fg-muted">
        We found no job board for {what}. Many employers use systems that CareerPilot can&apos;t read. If
        you have a link to one of its jobs, try that. On the{" "}
        <Link href="/jobs" className={linkClasses}>
          Jobs page
        </Link>{" "}
        you can always add a single job by pasting its text.
      </p>
    );
  }
  return (
    <ul className="mt-5 divide-y divide-line rounded-lg ring-1 ring-line">
      {known.map((employer) => (
        <li key={employer.id} className="p-4">
          <InTheList employer={employer}>{employer.name} is in the list already.</InTheList>
        </li>
      ))}
      {found.map((employer) => (
        <li key={employer.page} className="p-4">
          <Found employer={employer} />
        </li>
      ))}
    </ul>
  );
}

/** Its name, how much is open there, and a few of the jobs, to tell whether it's the right one. */
function Found({ employer }: { employer: FoundEmployer }) {
  const add = useAddEmployer();
  if (add.data) {
    return (
      <InTheList employer={add.data} focus>
        {add.data.name} is in. Its jobs get their scores within a few minutes.
      </InTheList>
    );
  }
  const jobs = employer.open_jobs ? `${countOf(employer.open_jobs, "open job")} in Europe` : "No open jobs in Europe now";
  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          <p className="font-medium text-fg">{employer.name}</p>
          <p className="text-xs text-fg-muted">
            {jobs}.{" "}
            <a href={employer.page} target="_blank" rel="noopener noreferrer" className={linkClasses}>
              See its board on {systemName(employer.ats)}
            </a>
          </p>
        </div>
        <Button size="sm" onClick={() => add.mutate(employer.page)} disabled={add.isPending}>
          {add.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {add.isPending ? "Adding" : "Add"}
          <span className="sr-only"> {employer.name}</span>
        </Button>
      </div>
      {employer.examples.length ? (
        <ul className="space-y-1 text-sm text-fg-muted">
          {employer.examples.map(({ title, place }) => (
            <li key={title} className="truncate">
              <span className="text-fg">{title}</span>
              {place ? `, ${place}` : ""}
            </li>
          ))}
        </ul>
      ) : null}
      <Problem error={add.error} />
    </div>
  );
}

function InTheList({ employer, focus, children }: { employer: Company; focus?: boolean; children: React.ReactNode }) {
  return (
    <p className="text-sm text-fg">
      {children}{" "}
      {employer.open_jobs ? (
        <Link
          href={jobsAtHref(employer)}
          // The button that had the focus is gone.
          ref={focus ? (link) => link?.focus() : undefined}
          className={linkClasses}
        >
          See {countOf(employer.open_jobs, "job")}
        </Link>
      ) : (
        <span className="text-fg-muted">It has no open jobs in Europe now.</span>
      )}
    </p>
  );
}

function AllEmployers() {
  const id = useId();
  const [open, setOpen] = useState(false);
  const { data: employers, error, refetch } = useCompanies();
  if (!employers) {
    if (!error) return <Skeleton className="h-5 w-40" />;
    return (
      <div className="space-y-3">
        <Problem error={error} />
        <Button variant="secondary" size="sm" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  if (!employers.length) return null;
  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="inline-flex items-center gap-1.5 rounded-sm text-sm font-medium text-fg-muted transition-colors hover:text-fg"
      >
        All {countOf(employers.length, "employer")}
        <ChevronDown className={cn("size-4 transition-transform", open && "rotate-180")} aria-hidden="true" />
      </button>
      <ul id={id} hidden={!open} className={cn("mt-4 gap-x-10 gap-y-2.5 sm:grid-cols-2", open && "grid")}>
        {employers.map((employer) => (
          <li key={employer.id} className="flex items-baseline justify-between gap-4 text-sm">
            {employer.open_jobs ? (
              <Link href={jobsAtHref(employer)} className="truncate text-fg underline-offset-4 hover:underline">
                {employer.name}
              </Link>
            ) : (
              <span className="truncate text-fg">{employer.name}</span>
            )}
            <span className="shrink-0 text-xs tabular-nums text-fg-muted">{boardLabel(employer)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
