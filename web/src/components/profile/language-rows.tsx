"use client";

import { Plus, X } from "lucide-react";
import { useId } from "react";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { FieldError, Select } from "@/components/ui/field";
import type { SpokenLanguage } from "@/lib/api/client";
import { LANGUAGE_LEVELS, LANGUAGE_OPTIONS, languageName } from "@/lib/languages";
import { MAX_LANGUAGES } from "@/lib/profile";

/** A language and a level. Either is "" until someone picks it. */
export type LanguageRow = { code: string; level: string };

export const languageRowsSchema = z.array(
  z.object({
    code: z.string().min(1, "Choose a language, or remove this line."),
    level: z.string().min(1, "Choose how well you speak it."),
  }),
);

export function toSpokenLanguages(rows: LanguageRow[]): SpokenLanguage[] {
  // The schema has checked that both are picked, and the menus offer nothing else.
  return rows as SpokenLanguage[];
}

/** What's missing in each row, by its place in the list. */
export function rowProblems(rows: LanguageRow[]): Record<number, string> {
  const result = languageRowsSchema.safeParse(rows);
  const problems: Record<number, string> = {};
  for (const issue of result.error?.issues ?? []) problems[Number(issue.path[0])] ??= issue.message;
  return problems;
}

export function LanguageRows({
  rows,
  onChange,
  problems = {},
  unsure = [],
}: {
  rows: LanguageRow[];
  onChange: (rows: LanguageRow[]) => void;
  problems?: Record<number, string>;
  /** Languages that the CV names without saying how well. */
  unsure?: string[];
}) {
  const id = useId();
  const taken = new Set(rows.map((row) => row.code));

  function change(index: number, changes: Partial<LanguageRow>) {
    onChange(rows.map((row, other) => (other === index ? { ...row, ...changes } : row)));
  }

  return (
    <div className="space-y-3">
      {rows.length ? (
        <ul className="space-y-3">
          {rows.map((row, index) => {
            const problem = problems[index];
            const describedBy = problem ? `${id}-${index}` : undefined;
            const name = row.code ? languageName(row.code) : "this language";
            return (
              <li key={index} className="space-y-1.5">
                <div className="flex items-center gap-2">
                  <Select
                    aria-label="Language"
                    value={row.code}
                    onChange={(event) => change(index, { code: event.target.value })}
                    aria-invalid={(problem && !row.code) || undefined}
                    aria-describedby={describedBy}
                    className="min-w-0 sm:max-w-56"
                  >
                    <option value="">Choose a language</option>
                    {LANGUAGE_OPTIONS.map((option) => (
                      <option
                        key={option.code}
                        value={option.code}
                        disabled={option.code !== row.code && taken.has(option.code)}
                      >
                        {option.name}
                      </option>
                    ))}
                  </Select>
                  <Select
                    aria-label={`Your level in ${name}`}
                    value={row.level}
                    onChange={(event) => change(index, { level: event.target.value })}
                    aria-invalid={(problem && !row.level) || undefined}
                    aria-describedby={describedBy}
                    className="min-w-0 sm:max-w-56"
                  >
                    <option value="">Choose a level</option>
                    {LANGUAGE_LEVELS.map((level) => (
                      <option key={level.value} value={level.value}>
                        {level.label}
                      </option>
                    ))}
                  </Select>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => onChange(rows.filter((_, other) => other !== index))}
                    aria-label={`Remove ${name}`}
                  >
                    <X aria-hidden="true" />
                  </Button>
                </div>
                <FieldError id={describedBy}>{problem}</FieldError>
                {!problem && !row.level && unsure.includes(row.code) ? (
                  <CheckNote>Your CV doesn&apos;t say how well you speak it.</CheckNote>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : null}
      {rows.length < MAX_LANGUAGES ? (
        <Button variant="secondary" size="sm" onClick={() => onChange([...rows, { code: "", level: "" }])}>
          <Plus aria-hidden="true" />
          Add a language
        </Button>
      ) : null}
    </div>
  );
}
