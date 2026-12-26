"use client";

import { LoaderCircle } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { describedBy, Field, Input, Select } from "@/components/ui/field";
import { MonthYearInput } from "@/components/ui/month-year-input";
import { Problem } from "@/components/ui/problem";
import { useSayWhatItIs } from "@/lib/api/attachments";
import type { AttachmentDetail, AttachmentInput, AttachmentKind } from "@/lib/api/client";
import { ATTACHMENT_KINDS, isDate, KIND_OPTIONS } from "@/lib/attachments";

type Values = { kind: AttachmentKind; title: string; issuer: string; issued_on: string };

const valuesOf = ({ kind, title, issuer, issued_on }: AttachmentDetail): Values => ({
  kind,
  title: title ?? "",
  issuer: issuer ?? "",
  issued_on: issued_on ?? "",
});

const inputOf = ({ kind, title, issuer, issued_on }: Values): AttachmentInput => ({
  kind,
  title: title.trim() || null,
  issuer: issuer.trim() || null,
  issued_on: issued_on || null,
});

function howSorted({ read_by, is_scan, is_read }: AttachmentDetail): string {
  if (!is_read) return "There are no words in it that a program could read, so please say what it is.";
  if (is_scan) {
    return "Landswell's own server read the words off the picture, and no language model has seen them. Correct what's wrong.";
  }
  if (read_by) return `${read_by} sorted it by its first page. Correct what's wrong.`;
  return "Rules sorted it by its words, and no language model has seen it. Correct what's wrong.";
}

/** What we made of a document. Its name and what we do with it follow from that. */
export function WhatItIs({ attachment }: { attachment: AttachmentDetail }) {
  const id = useId();
  const save = useSayWhatItIs(attachment.id);
  const [saved, flash] = useSavedFlash();
  const [values, setValues] = useState(() => valuesOf(attachment));
  const words = ATTACHMENT_KINDS[values.kind];
  const changed = JSON.stringify(values) !== JSON.stringify(valuesOf(attachment));
  const wrongDate = values.issued_on && !isDate(values.issued_on) ? "Give the year, such as 2024." : undefined;
  const set = (change: Partial<Values>) => setValues((now) => ({ ...now, ...change }));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (wrongDate) return;
    save.mutate(inputOf(values), {
      onSuccess: (attachment) => {
        setValues(valuesOf(attachment));
        flash();
      },
    });
  }

  return (
    <Card aria-labelledby={`${id}-title`}>
      <CardHeader
        id={`${id}-title`}
        title="What it is"
        description={attachment.checked ? undefined : howSorted(attachment)}
      />
      <form onSubmit={submit} className="space-y-4">
        <Field id={`${id}-kind`} label="Kind">
          <Select
            id={`${id}-kind`}
            value={values.kind}
            onChange={(event) => set({ kind: event.target.value as AttachmentKind })}
          >
            {KIND_OPTIONS.map((kind) => (
              <option key={kind} value={kind}>
                {ATTACHMENT_KINDS[kind].label}
              </option>
            ))}
          </Select>
        </Field>
        <Field id={`${id}-what`} label={words.title}>
          <Input
            id={`${id}-what`}
            value={values.title}
            maxLength={200}
            placeholder={words.like}
            onChange={(event) => set({ title: event.target.value })}
          />
        </Field>
        {words.issuer ? (
          <Field id={`${id}-from`} label={words.issuer}>
            <Input
              id={`${id}-from`}
              value={values.issuer}
              maxLength={200}
              onChange={(event) => set({ issuer: event.target.value })}
            />
          </Field>
        ) : null}
        <Field id={`${id}-date`} label="Date" optional error={wrongDate}>
          <MonthYearInput
            id={`${id}-date`}
            label="Its"
            value={values.issued_on}
            onChange={(issued_on) => set({ issued_on })}
            invalid={Boolean(wrongDate)}
            describedBy={describedBy(`${id}-date`, { error: wrongDate })["aria-describedby"]}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-3">
          {changed || !attachment.checked ? (
            <Button type="submit" size="sm" disabled={save.isPending}>
              {save.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
              {changed ? "Save" : "That's right"}
            </Button>
          ) : null}
          <span role="status" className="text-sm text-fg-muted">
            {saved ? "Saved" : null}
          </span>
        </div>
        <Problem error={save.error} />
      </form>
    </Card>
  );
}
