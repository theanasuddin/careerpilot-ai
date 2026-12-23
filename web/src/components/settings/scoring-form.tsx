"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useMemo, useState, type CSSProperties } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { applyServerErrors } from "@/components/forms/apply-server-errors";
import { FormFooter } from "@/components/forms/form-footer";
import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { useStoredValues } from "@/components/forms/use-stored-values";
import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { MultiChoiceChips, SingleChoiceChips } from "@/components/ui/choice-chips";
import { FieldError } from "@/components/ui/field";
import type { Scoring } from "@/lib/api/client";
import { useSaveScoring } from "@/lib/api/queries";
import { PART_LABELS, PARTS, shares, type Part } from "@/lib/match";

const MOST = 50;

const ABOUT: Record<Part, string> = {
  skills: "The skills the ad asks for. What it must have counts twice as much as a plus.",
  experience: "Your years and level next to the ad's.",
  role: "Whether the job is the kind you look for, by its title and by what the ad is about.",
  languages: "The languages it needs, next to your levels.",
  place: "Your places, ways of working and kinds of job.",
  education: "The degree it asks for.",
};

const LIMITS = [
  { value: "language", label: "A language I don't speak" },
  { value: "level", label: "A level far from mine" },
  { value: "role", label: "Another line of work" },
  { value: "skills", label: "Few of the skills it must have" },
] as const;
type LimitName = (typeof LIMITS)[number]["value"];

const weight = z.number().int().min(0).max(100);

const scoringSchema = z.object({
  weights: z
    .object({
      skills: weight,
      experience: weight,
      role: weight,
      languages: weight,
      place: weight,
      education: weight,
    })
    .refine((weights) => PARTS.some((part) => weights[part] > 0), "At least one part has to count."),
  limits: z.array(z.enum(["language", "level", "role", "skills"])),
  places: z.enum(["mine", "all"]),
});

type ScoringValues = z.infer<typeof scoringSchema>;

function toValues(scoring: Scoring): ScoringValues {
  return {
    weights: scoring.weights,
    limits: LIMITS.map((limit) => limit.value).filter((name) => scoring[`limit_${name}`]),
    places: scoring.only_my_places ? "mine" : "all",
  };
}

export function ScoringForm({ scoring }: { scoring: Scoring }) {
  const save = useSaveScoring();
  const [saved, flashSaved] = useSavedFlash();
  const [formError, setFormError] = useState<string | null>(null);

  const stored = useMemo(() => toValues(scoring), [scoring]);
  const {
    control,
    register,
    handleSubmit,
    reset,
    setError,
    setValue,
    formState: { errors, isDirty },
  } = useForm<ScoringValues>({ resolver: zodResolver(scoringSchema), defaultValues: stored });
  useStoredValues(reset, stored);
  useUnsavedWarning(isDirty);
  const weights = useWatch({ control, name: "weights" });
  const percent = shares(weights);
  const usual = PARTS.every((part) => weights[part] === scoring.usual_weights[part]);

  async function onSubmit(values: ScoringValues) {
    setFormError(null);
    try {
      const on = (name: LimitName) => values.limits.includes(name);
      const saved = await save.mutateAsync({
        weights: values.weights,
        limit_language: on("language"),
        limit_level: on("level"),
        limit_role: on("role"),
        limit_skills: on("skills"),
        only_my_places: values.places === "mine",
      });
      reset(toValues(saved));
      flashSaved();
    } catch (error) {
      setFormError(applyServerErrors(error, ["weights"], setError));
    }
  }

  return (
    <Card id="scoring" aria-labelledby="scoring-title" className="scroll-mt-24">
      <CardHeader
        id="scoring-title"
        title="How scores are made"
        description="Six parts add up to a score from 0 to 100. From 75 a job is a strong match, and from 55 a possible one."
      />
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-7">
        <fieldset className="space-y-4">
          <legend className="mb-3 text-sm font-medium text-fg">How much each part counts</legend>
          {PARTS.map((part) => (
            <div key={part} className="grid items-center gap-x-6 gap-y-1 sm:grid-cols-[minmax(0,1fr)_14rem]">
              <div>
                <label htmlFor={`weight-${part}`} className="text-sm text-fg">
                  {PART_LABELS[part]}
                </label>
                <p id={`weight-${part}-hint`} className="text-xs leading-relaxed text-fg-muted">
                  {ABOUT[part]}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <input
                  id={`weight-${part}`}
                  type="range"
                  min={0}
                  max={MOST}
                  step={5}
                  aria-describedby={`weight-${part}-hint`}
                  aria-valuetext={`${percent[part]}%`}
                  className="slider min-w-0 flex-1"
                  style={{ "--filled": weights[part] / MOST } as CSSProperties}
                  {...register(`weights.${part}`, { valueAsNumber: true })}
                />
                <span className="w-10 text-right text-sm tabular-nums text-fg">{percent[part]}%</span>
              </div>
            </div>
          ))}
          <div className="flex flex-wrap items-center gap-3 empty:hidden">
            <FieldError>{errors.weights?.message ?? errors.weights?.root?.message}</FieldError>
            {usual ? null : (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setValue("weights", scoring.usual_weights, { shouldDirty: true })}
              >
                Back to the usual shares
              </Button>
            )}
          </div>
        </fieldset>

        <div className="space-y-1.5">
          <Controller
            control={control}
            name="limits"
            render={({ field }) => (
              <MultiChoiceChips
                name="limits"
                legend="What keeps a score low, whatever else fits"
                options={LIMITS.map((limit) => ({ ...limit }))}
                value={field.value}
                onChange={field.onChange}
              />
            )}
          />
          <p className="text-xs leading-relaxed text-fg-muted">
            A job that needs a language you don&apos;t speak stays at 40 or below, for example. Untick
            what shouldn&apos;t hold a job back.
          </p>
        </div>

        <div className="space-y-1.5">
          <Controller
            control={control}
            name="places"
            render={({ field }) => (
              <SingleChoiceChips
                name="places"
                legend="Jobs to show first"
                options={[
                  { value: "mine", label: "In my places" },
                  { value: "all", label: "Everywhere" },
                ]}
                value={field.value}
                onChange={(value) => field.onChange(value ?? "mine")}
              />
            )}
          />
          <p className="text-xs leading-relaxed text-fg-muted">
            Remote jobs that you can do from home count as your places too. The Jobs page can always
            show the others.
          </p>
        </div>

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
        <p className="text-xs text-fg-muted demo:hidden">
          Want to know how often the scores are right?{" "}
          <Link href="/jobs/rate" className="font-medium text-accent-text underline-offset-4 hover:underline">
            Rate 40 jobs
          </Link>{" "}
          and compare.
        </p>
      </form>
    </Card>
  );
}
