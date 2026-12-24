"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { LoaderCircle } from "lucide-react";
import { useEffect, useId, useImperativeHandle, useMemo, useRef, useState, type Ref } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";

import { applyServerErrors } from "@/components/forms/apply-server-errors";
import { useStoredValues } from "@/components/forms/use-stored-values";
import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { describedBy, Field, FieldError, Input, Textarea } from "@/components/ui/field";
import { MonthYearInput } from "@/components/ui/month-year-input";
import type { ProfileItemInput } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { goTo } from "@/lib/go-to";
import { hintFor } from "@/lib/own-sections";
import {
  EMPTY_ITEM,
  KINDS,
  schemaFor,
  toItemInput,
  toItemValues,
  type ItemValues,
  type ListKind,
} from "@/lib/profile";

const FIELDS = [
  "title",
  "organization",
  "location",
  "start_date",
  "end_date",
  "is_current",
  "url",
  "points",
] as const;

export type ItemField = (typeof FIELDS)[number];

/** The field that something else led to, or "save" when this one has to be finished first. And the
 * word in it that it's about. */
export type ItemStart = { field: ItemField | "save"; word?: string | null };
export type ItemFormHandle = { hasChanges: boolean };

/** One job, degree, project or section of their own, with its own save and cancel buttons. */
export function ItemForm({
  kind,
  item,
  heading = "",
  taken = [],
  unsure = [],
  startAt,
  submitLabel,
  onSubmit,
  onCancel,
  ref,
}: {
  kind: ListKind;
  /** Null for a new one. */
  item: ProfileItemInput | null;
  /** What a new one is called to begin with. */
  heading?: string;
  /** Names that others have, where each can only be there once. */
  taken?: string[];
  /** Fields that don't stand word for word in the CV. */
  unsure?: string[];
  /** Where to begin, when something else led here. Each new object goes there again. */
  startAt?: ItemStart | null;
  submitLabel: string;
  /** May throw an ApiError, whose messages then show on the fields. */
  onSubmit: (item: ProfileItemInput) => Promise<void> | void;
  onCancel: () => void;
  ref?: Ref<ItemFormHandle>;
}) {
  const words = KINDS[kind];
  const id = useId();
  const save = useRef<HTMLButtonElement>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const stored = useMemo(() => (item ? toItemValues(item) : { ...EMPTY_ITEM, title: heading }), [item, heading]);
  const {
    register,
    control,
    handleSubmit,
    reset,
    setError,
    setFocus,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<ItemValues>({
    resolver: zodResolver(schemaFor(kind)),
    defaultValues: stored,
  });
  const [isCurrent, typed] = useWatch({ control, name: ["is_current", "title"] });
  useStoredValues(reset, stored);
  useUnsavedWarning(isDirty);
  useImperativeHandle(ref, () => ({ hasChanges: isDirty }), [isDirty]);
  useEffect(() => {
    if (!startAt) setFocus(heading ? "points" : "title");
    else if (startAt.field === "save") goTo(save.current);
    else goTo(document.getElementById(`${id}-${startAt.field}`), { word: startAt.word });
  }, [heading, id, setFocus, startAt]);

  async function submit(values: ItemValues) {
    setFormError(null);
    if (taken.some((name) => name.toLowerCase() === values.title.toLowerCase())) {
      setError("title", { message: "You have one with this heading already." }, { shouldFocus: true });
      return;
    }
    try {
      await onSubmit(toItemInput(values, item?.on_cv));
    } catch (error) {
      setFormError(applyServerErrors(error, FIELDS, setError));
    }
  }

  function field(name: ItemField, hint?: string) {
    const fieldId = `${id}-${name}`;
    const error = errors[name]?.message;
    const note = name.endsWith("_date") ? "This date couldn't be read." : "Not word for word in your CV. Is it right?";
    const shown = unsure.includes(name) ? <CheckNote>{note}</CheckNote> : hint;
    return {
      id: fieldId,
      error,
      hint: shown,
      aria: describedBy(fieldId, { hint: shown, error }),
    };
  }

  function dateField(name: "start_date" | "end_date", label: string, disabled = false) {
    const { id: fieldId, error, hint, aria } = field(name);
    return (
      <Field id={fieldId} label={label} optional error={error} hint={hint}>
        <Controller
          control={control}
          name={name}
          render={({ field: input }) => (
            <MonthYearInput
              ref={input.ref}
              id={fieldId}
              label={label}
              value={disabled ? "" : input.value}
              onChange={input.onChange}
              disabled={disabled}
              invalid={Boolean(error)}
              describedBy={aria["aria-describedby"]}
            />
          )}
        />
      </Field>
    );
  }

  const title = field("title");
  const organization = field("organization");
  const location = field("location");
  const url = field("url");
  const isOwn = kind === "own";
  const points = field("points", isOwn ? hintFor(typed) : "One point per line.");
  const range = words.dates === "range" || Boolean(item?.start_date);

  return (
    <form
      onSubmit={handleSubmit(submit)}
      noValidate
      className="space-y-5 rounded-lg bg-fill p-4 ring-1 ring-line md:p-5"
    >
      <div className="grid gap-5 md:grid-cols-2">
        <Field id={title.id} label={words.title} error={title.error} hint={title.hint}>
          <Input id={title.id} {...register("title")} {...title.aria} />
        </Field>
        {words.organization ? (
          <Field id={organization.id} label={words.organization} optional error={organization.error} hint={organization.hint}>
            <Input id={organization.id} {...register("organization")} {...organization.aria} />
          </Field>
        ) : null}
        {words.location ? (
          <Field id={location.id} label="Place" optional className="md:col-span-2" error={location.error} hint={location.hint}>
            <Input id={location.id} {...register("location")} {...location.aria} />
          </Field>
        ) : null}
        {range ? dateField("start_date", "Start") : null}
        {words.dates ? dateField("end_date", range ? "End" : "Date", isCurrent) : null}
        {words.ongoing ? (
          <label className="flex w-fit cursor-pointer items-center gap-2 text-sm text-fg md:col-span-2">
            <input type="checkbox" className="size-4 accent-accent-fill" {...register("is_current")} />
            {words.ongoing}
          </label>
        ) : null}
        {words.link || item?.url ? (
          <Field id={url.id} label="Link" optional className="md:col-span-2" error={url.error} hint={url.hint}>
            <Input id={url.id} type="url" inputMode="url" placeholder="github.com/you/project" {...register("url")} {...url.aria} />
          </Field>
        ) : null}
        <Field id={points.id} label={words.points} optional={!isOwn} className="md:col-span-2" error={points.error} hint={points.hint}>
          <Textarea
            id={points.id}
            rows={isOwn ? 4 : 6}
            className={cn("field-sizing-content", !isOwn && "min-h-40!")}
            {...register("points")}
            {...points.aria}
          />
        </Field>
      </div>
      <FieldError>{formError ?? (startAt?.field === "save" ? "Save this one first, or cancel it." : null)}</FieldError>
      <div className="flex gap-2">
        <Button ref={save} type="submit" size="sm" disabled={isSubmitting}>
          {isSubmitting ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {submitLabel}
        </Button>
        <Button variant="ghost" size="sm" onClick={onCancel} disabled={isSubmitting}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
