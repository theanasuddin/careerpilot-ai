"use client";

import type { ReactNode } from "react";
import { Controller, get, useFormContext, useWatch } from "react-hook-form";

import { CheckNote } from "@/components/ui/check-note";
import { describedBy, Field, Input, Textarea } from "@/components/ui/field";
import { TagInput } from "@/components/ui/tag-input";
import { MAX_LINKS } from "@/lib/profile";

/** Errors sit on the list or on one of its entries. Show the first there is. */
export function firstError(error: unknown): string | undefined {
  if (!error || typeof error !== "object") return undefined;
  if ("message" in error && typeof error.message === "string") return error.message;
  if ("root" in error) return firstError(error.root);
  return Array.isArray(error) ? firstError(error.find(Boolean)) : undefined;
}

/**
 * Name, headline, place, links and summary. The profile page and the CV review share them,
 * so the names get a prefix there: "profile.full_name".
 */
export function AboutFields({ prefix = "", unsure = [] }: { prefix?: string; unsure?: string[] }) {
  const {
    register,
    control,
    formState: { errors },
  } = useFormContext();
  const summary = useWatch({ control, name: `${prefix}summary` }) as string | undefined;

  function field(name: string, hint?: ReactNode) {
    const error = firstError(get(errors, `${prefix}${name}`));
    const shown = unsure.includes(name) ? <CheckNote>Not word for word in your CV. Is it right?</CheckNote> : hint;
    return { error, hint: shown, aria: describedBy(name, { hint: shown, error }) };
  }

  const fullName = field("full_name");
  const headline = field("headline", "One line, like the one under your name on LinkedIn.");
  const city = field("city");
  const country = field("country");
  const links = field("links", "Your portfolio, GitHub or LinkedIn. Press Enter after each one.");
  const about = field(
    "summary",
    `A few sentences in your own words. Letters are written to match your tone. ${(summary ?? "").length.toLocaleString("en")} of 2,000 characters.`,
  );

  return (
    <div className="grid gap-5 md:grid-cols-2">
      <Field id="full_name" label="Full name" error={fullName.error} hint={fullName.hint}>
        <Input id="full_name" autoComplete="name" {...register(`${prefix}full_name`)} {...fullName.aria} />
      </Field>
      <Field id="headline" label="Headline" error={headline.error} hint={headline.hint}>
        <Input
          id="headline"
          placeholder="Data engineer, Python and Spark"
          {...register(`${prefix}headline`)}
          {...headline.aria}
        />
      </Field>
      <Field id="city" label="City" optional error={city.error} hint={city.hint}>
        <Input id="city" autoComplete="address-level2" {...register(`${prefix}city`)} {...city.aria} />
      </Field>
      <Field id="country" label="Country" optional error={country.error} hint={country.hint}>
        <Input id="country" autoComplete="country-name" {...register(`${prefix}country`)} {...country.aria} />
      </Field>
      <Field id="links" label="Links" optional className="md:col-span-2" error={links.error} hint={links.hint}>
        <Controller
          control={control}
          name={`${prefix}links`}
          render={({ field: input }) => (
            <TagInput
              id="links"
              value={input.value as string[]}
              onChange={input.onChange}
              placeholder="github.com/you"
              max={MAX_LINKS}
              maxLength={500}
              itemLabel="link"
              invalid={Boolean(links.error)}
              describedBy={links.aria["aria-describedby"]}
            />
          )}
        />
      </Field>
      <Field id="summary" label="Summary" optional className="md:col-span-2" error={about.error} hint={about.hint}>
        <Textarea id="summary" rows={5} {...register(`${prefix}summary`)} {...about.aria} />
      </Field>
    </div>
  );
}
