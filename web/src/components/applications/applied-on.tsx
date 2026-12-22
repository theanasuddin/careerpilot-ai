"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { FieldError, Input } from "@/components/ui/field";
import { useChangeApplication } from "@/lib/api/applications";
import type { Application } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { dayOf, isoDay } from "@/lib/applications";

/** The day someone applied, which they can put right. */
export function AppliedOn({ application }: { application: Application }) {
  const { id, applied_on: appliedOn } = application;
  const change = useChangeApplication();
  // Null while it only stands there to be read.
  const [draft, setDraft] = useState<string | null>(null);

  if (appliedOn && draft === null) {
    const date = dayOf(appliedOn).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
    return (
      <p className="text-sm text-fg-muted">
        You applied on <span className="text-fg">{date}</span>.{" "}
        <button
          type="button"
          onClick={() => setDraft(appliedOn)}
          className="font-medium text-accent-text underline-offset-4 hover:underline"
        >
          Change
        </button>
      </p>
    );
  }

  function save(event: FormEvent) {
    event.preventDefault();
    if (draft) change.mutate({ id, applied_on: draft }, { onSuccess: () => setDraft(null) });
  }

  return (
    <form onSubmit={save} className="flex flex-wrap items-center gap-3">
      <label htmlFor="applied-on" className="text-sm text-fg-muted">
        When did you apply?
      </label>
      <Input
        id="applied-on"
        type="date"
        max={isoDay(new Date())}
        value={draft ?? ""}
        onChange={(event) => setDraft(event.target.value)}
        className="w-40 py-1.5"
      />
      <Button type="submit" size="sm" variant="secondary" disabled={!draft || change.isPending}>
        Save
      </Button>
      {appliedOn ? (
        <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>
          Cancel
        </Button>
      ) : null}
      <FieldError>{messageOf(change.error)}</FieldError>
    </form>
  );
}
