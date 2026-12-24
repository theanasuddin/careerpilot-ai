"use client";

import { useId, type ReactNode } from "react";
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
 * Name, phone, headline, place, links and summary. The profile page and the CV review share them,
 * so the names get a prefix there: "profile.full_name". On the profile page they have an `id` of
 * their own, so that something else can lead there: "about-phone".
 */
export function AboutFields({ id, prefix = "", unsure = [] }: { id?: string; prefix?: string; unsure?: string[] }) {
  const anyId = useId();
  const formId = id ?? anyId;
  const {
    register,
    control,
    formState: { errors },
  } = useFormContext();
  const summary = useWatch({ control, name: `${prefix}summary` }) as string | undefined;

  function field(name: string, hint?: ReactNode) {
    const id = `${formId}-${name}`;
    const error = firstError(get(errors, `${prefix}${name}`));
    const shown = unsure.includes(name) ? <CheckNote>Not word for word in your CV. Is it right?</CheckNote> : hint;
    return { id, error, hint: shown, aria: describedBy(id, { hint: shown, error }) };
  }

  const fullName = field("full_name");
  const phone = field("phone", "Goes at the top of your CV and your letters. No model gets to see it.");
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
      <Field id={fullName.id} label="Full name" error={fullName.error} hint={fullName.hint}>
        <Input id={fullName.id} autoComplete="name" {...register(`${prefix}full_name`)} {...fullName.aria} />
      </Field>
      <Field id={phone.id} label="Phone" optional error={phone.error} hint={phone.hint}>
        <Input
          id={phone.id}
          type="tel"
          autoComplete="tel"
          placeholder="+358 40 123 4567"
          {...register(`${prefix}phone`)}
          {...phone.aria}
        />
      </Field>
      <Field
        id={headline.id}
        label="Headline"
        className="md:col-span-2"
        error={headline.error}
        hint={headline.hint}
      >
        <Input
          id={headline.id}
          placeholder="Data engineer, Python and Spark"
          {...register(`${prefix}headline`)}
          {...headline.aria}
        />
      </Field>
      <Field id={city.id} label="City" optional error={city.error} hint={city.hint}>
        <Input id={city.id} autoComplete="address-level2" {...register(`${prefix}city`)} {...city.aria} />
      </Field>
      <Field id={country.id} label="Country" optional error={country.error} hint={country.hint}>
        <Input id={country.id} autoComplete="country-name" {...register(`${prefix}country`)} {...country.aria} />
      </Field>
      <Field id={links.id} label="Links" optional className="md:col-span-2" error={links.error} hint={links.hint}>
        <Controller
          control={control}
          name={`${prefix}links`}
          render={({ field: input }) => (
            <TagInput
              id={links.id}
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
      <Field id={about.id} label="Summary" optional className="md:col-span-2" error={about.error} hint={about.hint}>
        <Textarea
          id={about.id}
          rows={5}
          className="min-h-32! field-sizing-content"
          {...register(`${prefix}summary`)}
          {...about.aria}
        />
      </Field>
    </div>
  );
}
