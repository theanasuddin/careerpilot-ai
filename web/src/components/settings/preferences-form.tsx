"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";

import { applyServerErrors } from "@/components/forms/apply-server-errors";
import { FormFooter } from "@/components/forms/form-footer";
import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { useStoredValues } from "@/components/forms/use-stored-values";
import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { canPick } from "@/components/today/setup-checklist";
import { ButtonLink } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { MultiChoiceChips, SingleChoiceChips } from "@/components/ui/choice-chips";
import { Field, FieldError } from "@/components/ui/field";
import { TagInput } from "@/components/ui/tag-input";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { Preferences, Schemas } from "@/lib/api/client";
import { useProfile, useSavePreferences } from "@/lib/api/queries";

import { placesFrom, Suggestions, titlesFrom } from "./suggestions";

type WorkMode = NonNullable<Schemas["PreferencesIn"]["work_modes"]>[number];
type EmploymentType = NonNullable<Schemas["PreferencesIn"]["employment_types"]>[number];
type Seniority = NonNullable<Schemas["PreferencesIn"]["seniority"]>;

const WORK_MODES: { value: WorkMode; label: string }[] = [
  { value: "onsite", label: "On-site" },
  { value: "hybrid", label: "Hybrid" },
  { value: "remote", label: "Remote" },
];

const EMPLOYMENT_TYPES: { value: EmploymentType; label: string }[] = [
  { value: "full_time", label: "Full-time" },
  { value: "part_time", label: "Part-time" },
  { value: "contract", label: "Contract" },
  { value: "internship", label: "Internship" },
  { value: "thesis", label: "Thesis" },
];

const SENIORITY: { value: Seniority; label: string }[] = [
  { value: "junior", label: "Junior" },
  { value: "mid", label: "Mid-level" },
  { value: "senior", label: "Senior" },
  { value: "lead", label: "Lead" },
];

const item = z.string().trim().min(1).max(80, "Keep each one under 80 characters.");

const preferencesSchema = z.object({
  job_titles: z.array(item).max(20, "Up to 20 job titles."),
  locations: z.array(item).max(20, "Up to 20 places."),
  work_modes: z.array(z.enum(["onsite", "hybrid", "remote"])),
  employment_types: z.array(z.enum(["full_time", "part_time", "contract", "internship", "thesis"])),
  seniority: z.enum(["junior", "mid", "senior", "lead"]).nullable(),
  excluded_companies: z.array(item).max(50, "Up to 50 companies."),
});

type PreferencesValues = z.infer<typeof preferencesSchema>;

const FIELDS = [
  "job_titles",
  "locations",
  "work_modes",
  "employment_types",
  "seniority",
  "excluded_companies",
] as const;

function toValues(preferences: Preferences): PreferencesValues {
  return {
    job_titles: preferences.job_titles,
    locations: preferences.locations,
    work_modes: preferences.work_modes,
    employment_types: preferences.employment_types,
    seniority: preferences.seniority ?? null,
    excluded_companies: preferences.excluded_companies,
  };
}

export function PreferencesForm({ preferences }: { preferences: Preferences }) {
  const save = useSavePreferences();
  const profile = useProfile().data;
  const [saved, flashSaved] = useSavedFlash();
  const [formError, setFormError] = useState<string | null>(null);
  // Whether this was the last thing missing before the first picks can come.
  const [allSet, setAllSet] = useState(false);
  useOnLeave(() => setAllSet(false));

  const stored = useMemo(() => toValues(preferences), [preferences]);
  const {
    control,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isDirty },
  } = useForm<PreferencesValues>({
    resolver: zodResolver(preferencesSchema),
    defaultValues: stored,
  });
  useStoredValues(reset, stored);
  useUnsavedWarning(isDirty);

  async function onSubmit(values: PreferencesValues) {
    setFormError(null);
    try {
      const now = await save.mutateAsync(values);
      reset(toValues(now));
      flashSaved();
      if (profile && !canPick(profile, preferences)) setAllSet(canPick(profile, now));
    } catch (error) {
      setFormError(applyServerErrors(error, FIELDS, setError));
    }
  }

  return (
    <Card id="preferences" aria-labelledby="preferences-title" className="scroll-mt-24">
      <CardHeader
        id="preferences-title"
        title="What you're looking for"
        description="CareerPilot uses these to pick which jobs reach you and how it scores them."
      />
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-6">
        <Field
          id="job_titles"
          label="Job titles"
          hint="Press Enter after each one. Similar titles count too, so Data Engineer also finds Analytics Engineer."
          error={errors.job_titles?.message ?? errors.job_titles?.find?.((e) => e)?.message}
        >
          <Controller
            control={control}
            name="job_titles"
            render={({ field, fieldState }) => (
              <>
                <TagInput
                  id="job_titles"
                  value={field.value}
                  onChange={field.onChange}
                  placeholder="Data Engineer, Backend Developer"
                  max={20}
                  itemLabel="job title"
                  invalid={Boolean(fieldState.error)}
                  describedBy={fieldState.error ? "job_titles-error" : "job_titles-hint"}
                />
                {profile && !stored.job_titles.length ? (
                  <Suggestions
                    label="job titles"
                    itemLabel="job title"
                    values={titlesFrom(profile)}
                    chosen={field.value}
                    onAdd={(title) => field.onChange([...field.value, title])}
                  />
                ) : null}
              </>
            )}
          />
        </Field>

        <Field
          id="locations"
          label="Places"
          hint="Cities or countries. Add Remote if fully remote jobs anywhere in Europe suit you."
          error={errors.locations?.message ?? errors.locations?.find?.((e) => e)?.message}
        >
          <Controller
            control={control}
            name="locations"
            render={({ field, fieldState }) => (
              <>
                <TagInput
                  id="locations"
                  value={field.value}
                  onChange={field.onChange}
                  placeholder="Tampere, Helsinki"
                  max={20}
                  itemLabel="place"
                  invalid={Boolean(fieldState.error)}
                  describedBy={fieldState.error ? "locations-error" : "locations-hint"}
                />
                {profile && !stored.locations.length ? (
                  <Suggestions
                    label="places"
                    itemLabel="place"
                    values={placesFrom(profile)}
                    chosen={field.value}
                    onAdd={(place) => field.onChange([...field.value, place])}
                  />
                ) : null}
              </>
            )}
          />
        </Field>

        <div className="grid gap-6 md:grid-cols-2">
          <div className="space-y-1.5">
            <Controller
              control={control}
              name="work_modes"
              render={({ field }) => (
                <MultiChoiceChips
                  name="work_modes"
                  legend="Ways of working"
                  options={WORK_MODES}
                  value={field.value}
                  onChange={field.onChange}
                />
              )}
            />
            <p className="text-xs text-fg-muted">Leave all unticked if any is fine.</p>
            <FieldError>{errors.work_modes?.message}</FieldError>
          </div>
          <div className="space-y-1.5">
            <Controller
              control={control}
              name="seniority"
              render={({ field }) => (
                <SingleChoiceChips
                  name="seniority"
                  legend="Level"
                  options={SENIORITY}
                  value={field.value}
                  onChange={field.onChange}
                  noneLabel="Any"
                />
              )}
            />
            <FieldError>{errors.seniority?.message}</FieldError>
          </div>
        </div>

        <div className="space-y-1.5">
          <Controller
            control={control}
            name="employment_types"
            render={({ field }) => (
              <MultiChoiceChips
                name="employment_types"
                legend="Kinds of job"
                options={EMPLOYMENT_TYPES}
                value={field.value}
                onChange={field.onChange}
              />
            )}
          />
          <p className="text-xs text-fg-muted">Leave all unticked if any is fine.</p>
          <FieldError>{errors.employment_types?.message}</FieldError>
        </div>

        <Field
          id="excluded_companies"
          label="Companies to skip"
          optional
          hint="Jobs from these companies won't show up, for example your current employer."
          error={errors.excluded_companies?.message ?? errors.excluded_companies?.find?.((e) => e)?.message}
        >
          <Controller
            control={control}
            name="excluded_companies"
            render={({ field, fieldState }) => (
              <TagInput
                id="excluded_companies"
                value={field.value}
                onChange={field.onChange}
                placeholder="Company name"
                max={50}
                itemLabel="company"
                invalid={Boolean(fieldState.error)}
                describedBy={fieldState.error ? "excluded_companies-error" : "excluded_companies-hint"}
              />
            )}
          />
        </Field>

        <FormFooter
          dirty={isDirty}
          saving={save.isPending}
          saved={saved}
          error={formError}
          onDiscard={() => {
            reset();
            setFormError(null);
          }}
        />
        {allSet ? (
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3" role="status">
            <p className="text-sm leading-relaxed">That&apos;s all it needs. Your first picks come in a minute or two.</p>
            <ButtonLink href="/today" variant="secondary" size="sm">
              Go to Today
            </ButtonLink>
          </div>
        ) : null}
      </form>
    </Card>
  );
}
