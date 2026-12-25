"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { LoaderCircle, Plus, X } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { useFieldArray, useForm } from "react-hook-form";

import { applyServerErrors } from "@/components/forms/apply-server-errors";
import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { describedBy, Field, FieldError, Input, Select } from "@/components/ui/field";
import { factsSchema, MOST_CONTACTS, NO_CONTACT, toJobFacts, type Facts } from "@/lib/adding";
import type { JobFactsInput } from "@/lib/api/client";
import { EMPLOYMENT_LABELS, WORK_MODE_LABELS } from "@/lib/jobs";

const FIELDS = [
  "title",
  "company",
  "location",
  "work_mode",
  "employment_type",
  "closes_on",
  "salary",
  "contacts",
  "url",
] as const;

type OneLine = Exclude<(typeof FIELDS)[number], "contacts">;

const NOT_SAID = "Not said";

/** What's known about a job that someone adds, for them to correct and complete. */
export function FactsForm({
  facts,
  said = {},
  inAd = false,
  submitLabel,
  pendingLabel,
  busy = false,
  onSubmit,
  beside,
}: {
  facts: Facts;
  /** The ad's own words about the last day to apply and the pay. */
  said?: { closes_on?: string | null; salary?: string | null };
  /** They come out of an ad, so what's empty wasn't in there. */
  inAd?: boolean;
  submitLabel: string;
  pendingLabel: string;
  /** They're stored, and something else comes next. */
  busy?: boolean;
  /** May throw an ApiError, whose messages then show on the fields. */
  onSubmit: (facts: JobFactsInput) => Promise<unknown>;
  /** Next to the button. */
  beside?: ReactNode;
}) {
  const id = useId();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Facts>({ resolver: zodResolver(factsSchema), defaultValues: facts });
  const people = useFieldArray({ control, name: "contacts" });
  const pending = busy || isSubmitting;

  async function submit(values: Facts) {
    setFormError(null);
    try {
      await onSubmit(toJobFacts(values));
    } catch (error) {
      setFormError(applyServerErrors(error, FIELDS, setError));
    }
  }

  /** What goes on a field and on what's around it. */
  function field(name: OneLine, hint?: ReactNode) {
    const error = errors[name]?.message;
    const missing = inAd && (name === "title" || name === "company") && !facts[name];
    const note = missing ? <CheckNote>We couldn&apos;t tell from the ad.</CheckNote> : hint;
    const fieldId = `${id}-${name}`;
    return {
      around: { id: fieldId, hint: note, error },
      control: { id: fieldId, ...register(name), ...describedBy(fieldId, { hint: note, error }) },
    };
  }

  const inItsWords = (words: string | null | undefined) =>
    words ? <span className="line-clamp-3">The ad says: &ldquo;{words}&rdquo;</span> : undefined;

  const title = field("title");
  const company = field("company");
  const location = field("location");
  const workMode = field("work_mode");
  const employmentType = field("employment_type");
  const closesOn = field("closes_on", inItsWords(said.closes_on));
  const salary = field("salary", inItsWords(said.salary));
  const url = field("url");

  return (
    <form onSubmit={handleSubmit(submit)} className="@container space-y-6" noValidate>
      <div className="grid grid-cols-1 gap-x-4 gap-y-5 @md:grid-cols-2">
        <Field label="Job title" className="@md:col-span-2" {...title.around}>
          <Input autoComplete="off" {...title.control} />
        </Field>
        <Field label="Employer" {...company.around}>
          <Input autoComplete="off" {...company.control} />
        </Field>
        <Field label="Place" optional {...location.around}>
          <Input autoComplete="off" placeholder="Tampere, Finland" {...location.control} />
        </Field>
        <Field label="Work mode" optional {...workMode.around}>
          <Select {...workMode.control}>
            <option value="">{NOT_SAID}</option>
            {Object.entries(WORK_MODE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Type" optional {...employmentType.around}>
          <Select {...employmentType.control}>
            <option value="">{NOT_SAID}</option>
            {Object.entries(EMPLOYMENT_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Last day to apply" optional {...closesOn.around}>
          <Input type="date" {...closesOn.control} />
        </Field>
        <Field label="Salary" optional {...salary.around}>
          <Input autoComplete="off" placeholder="4,500 to 5,500 € a month" {...salary.control} />
        </Field>
        <Field label="Link to the ad" optional className="@md:col-span-2" {...url.around}>
          <Input type="url" inputMode="url" autoComplete="off" {...url.control} />
        </Field>
      </div>

      <fieldset className="space-y-3">
        <legend className="text-sm font-medium text-fg">Who to ask</legend>
        {people.fields.map((person, index) => (
          <div key={person.id} className="flex items-start gap-2 rounded-lg bg-fill p-3 ring-1 ring-line">
            <div className="grid min-w-0 flex-1 grid-cols-1 gap-2 @md:grid-cols-2">
              {(["name", "role", "email", "phone"] as const).map((part) => {
                const partId = `${id}-${index}-${part}`;
                const error = errors.contacts?.[index]?.[part]?.message;
                return (
                  <div key={part} className="min-w-0 space-y-1">
                    <Input
                      id={partId}
                      aria-label={`${PARTS[part]} of person ${index + 1}`}
                      placeholder={PARTS[part]}
                      type={part === "email" ? "email" : part === "phone" ? "tel" : "text"}
                      autoComplete="off"
                      {...register(`contacts.${index}.${part}`)}
                      {...describedBy(partId, { error })}
                    />
                    <FieldError id={`${partId}-error`}>{error}</FieldError>
                  </div>
                );
              })}
            </div>
            <Button
              variant="ghost"
              size="icon"
              aria-label={`Remove person ${index + 1}`}
              onClick={() => people.remove(index)}
            >
              <X aria-hidden="true" />
            </Button>
          </div>
        ))}
        {people.fields.length < MOST_CONTACTS ? (
          <Button variant="secondary" size="sm" onClick={() => people.append(NO_CONTACT)}>
            <Plus aria-hidden="true" />
            {people.fields.length ? "Add another person" : "Add a person"}
          </Button>
        ) : null}
        <FieldError>{errors.contacts?.message ?? errors.contacts?.root?.message}</FieldError>
      </fieldset>

      <div className="space-y-3">
        <FieldError>{formError}</FieldError>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <Button type="submit" disabled={pending}>
            {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            {pending ? pendingLabel : submitLabel}
          </Button>
          {beside}
        </div>
      </div>
    </form>
  );
}

const PARTS = { name: "Name", role: "Role", email: "Email", phone: "Phone" };
