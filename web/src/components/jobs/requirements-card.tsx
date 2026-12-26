"use client";

import { Check, EqualApproximately, Minus, Plus, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useId, useState, type ReactNode } from "react";

import { useAddingSkills, type AddingSkills } from "@/components/profile/use-adding-skills";
import { Card, CardHeader } from "@/components/ui/card";
import { Chip, chipClasses } from "@/components/ui/chip";
import type { Job, JobSkill, RequirementLine, Requirements } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { shortLevel } from "@/lib/languages";
import type { Met } from "@/lib/match";
import {
  CONDITION_LABELS,
  describeNeed,
  experienceLabel,
  mentionsFinnish,
} from "@/lib/requirements";

import { SkillName } from "./job-card";

const LINES_SHOWN = 8;

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

function Row({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="grid gap-x-6 gap-y-1.5 sm:grid-cols-[8rem_minmax(0,1fr)]">
      <dt className="text-sm text-fg-muted">{term}</dt>
      <dd className="grid min-w-0 grid-cols-1 gap-2 text-sm text-fg">{children}</dd>
    </div>
  );
}

function Quote({ children }: { children: string }) {
  return <span className="block text-sm leading-relaxed text-fg-muted [overflow-wrap:anywhere]">&ldquo;{children}&rdquo;</span>;
}

function SkillChips({
  skills,
  label,
  adding,
}: {
  skills: JobSkill[];
  label: string;
  /** Left out where the profile doesn't come into it. */
  adding?: AddingSkills;
}) {
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label={label}>
      {skills.map((skill) => (
        <li key={skill.slug} className="flex">
          {adding && !skill.have ? (
            <button
              type="button"
              disabled={adding.busy}
              onClick={() => adding.add([skill.name])}
              title="Add it to your profile"
              aria-label={`Add ${skill.name} to your profile`}
              className={cn(chipClasses(), "transition-colors hover:bg-line hover:text-fg")}
            >
              <Plus className="size-3 shrink-0" aria-hidden="true" />
              {skill.name}
            </button>
          ) : (
            <Chip>
              <SkillName skill={skill} />
            </Chip>
          )}
        </li>
      ))}
    </ul>
  );
}

/** `compared` is null when the skills shouldn't be compared with the profile. */
function Skills({ requirements, compared }: { requirements: Requirements; compared: boolean | null }) {
  const { must_skills: must, nice_skills: nice, mentioned_skills: mentioned } = requirements;
  // Some ads never say what they require. Then the skills in the running text have to do.
  const main = must.length ? must : nice.length ? [] : mentioned;
  const theirs = useAddingSkills();
  const adding = compared ? theirs : undefined;
  if (!main.length && !nice.length) return null;

  return (
    <Row term={must.length || nice.length ? "Skills" : "Skills mentioned"}>
      {main.length ? <SkillChips skills={main} label="Skills it asks for" adding={adding} /> : null}
      {nice.length ? (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
          <span className="text-xs text-fg-muted">A plus:</span>
          <SkillChips skills={nice} label="Skills that are a plus" adding={adding} />
        </div>
      ) : null}
      {compared && [...main, ...nice].some(({ have }) => !have) ? (
        <p className="text-xs text-fg-muted">Know one that isn&apos;t on your profile? Press it to add it.</p>
      ) : null}
      {theirs.says}
      {compared === false ? (
        <p className="text-xs text-fg-muted">
          <Link href="/documents" className={linkClasses}>
            Upload your CV
          </Link>{" "}
          to see which of these you have.
        </p>
      ) : null}
    </Row>
  );
}

const MARKS: Record<Met, { icon: LucideIcon; label: string; className: string }> = {
  yes: { icon: Check, label: "On your profile", className: "text-success" },
  partly: { icon: EqualApproximately, label: "Partly, or something close", className: "text-fg" },
  no: { icon: Minus, label: "Not there", className: "text-fg-muted" },
};

function Mark({ met }: { met: Met | null }) {
  if (!met) {
    return (
      <span className="grid size-5 shrink-0 place-items-center" aria-hidden="true">
        <span className="size-1 rounded-full bg-fg-muted" />
      </span>
    );
  }
  const { icon: Icon, label, className } = MARKS[met];
  return (
    <span className={cn("grid size-5 shrink-0 place-items-center", className)}>
      <Icon className="size-3.5" aria-hidden="true" />
      <span className="sr-only">{label}: </span>
    </span>
  );
}

/** What on the profile answers a line of the ad. */
function Facts({ facts }: { facts: RequirementLine["facts"] }) {
  if (!facts.length) return null;
  return (
    <ul className="mt-1 space-y-1 text-xs leading-relaxed text-fg-muted">
      {facts.map((fact) => (
        <li key={`${fact.label}-${fact.text}`}>
          <span className={cn(fact.met !== "no" && "text-fg")}>{fact.label}:</span>{" "}
          {fact.quoted ? (
            <>
              &ldquo;{fact.text}&rdquo;{fact.where ? `, ${fact.where}` : ""}
            </>
          ) : (
            fact.text
          )}
        </li>
      ))}
    </ul>
  );
}

function Lines({ job, list, title }: { job: Job; list: "must" | "nice"; title: string }) {
  const [all, setAll] = useState(false);
  const [original, setOriginal] = useState(false);
  const lines = job.requirements?.[list] ?? [];
  if (!lines.length) return null;
  const translated = lines.some((line) => line.english);
  const shown = all ? lines : lines.slice(0, LINES_SHOWN);

  return (
    <section className="min-w-0 space-y-3">
      <h3 className="text-sm font-semibold text-fg">{title}</h3>
      <ul className="space-y-3 text-sm leading-relaxed text-fg">
        {shown.map((line, index) => {
          // A line that has no English version stays in the ad's own language.
          const english = original ? null : line.english;
          return (
            <li key={index} className="flex gap-2 [overflow-wrap:anywhere]">
              <Mark met={line.met} />
              <div className="min-w-0">
                <p lang={english ? undefined : (job.language ?? undefined)}>{english ?? line.text}</p>
                <Facts facts={line.facts} />
              </div>
            </li>
          );
        })}
      </ul>
      <div className="flex flex-wrap gap-x-4 text-sm empty:hidden">
        {lines.length > LINES_SHOWN ? (
          <button type="button" onClick={() => setAll(!all)} className={linkClasses}>
            {all ? "Show fewer" : `Show all ${lines.length}`}
          </button>
        ) : null}
        {translated ? (
          <button type="button" onClick={() => setOriginal(!original)} className={linkClasses}>
            {original ? "Show in English" : "Show the original words"}
          </button>
        ) : null}
      </div>
    </section>
  );
}

/** What the ad asks for: skills, experience, languages, conditions, and its own lines. `plain`
 * says nothing about how the profile answers them. */
export function RequirementsCard({ job, plain = false }: { job: Job; plain?: boolean }) {
  const id = useId();
  const { requirements } = job;
  if (!requirements) return null;
  const experience = experienceLabel(job);
  const hasLines = requirements.must.length > 0 || requirements.nice.length > 0;

  return (
    <Card aria-labelledby={id}>
      <CardHeader id={id} title="What they ask for" />
      <dl className="space-y-5">
        <Skills requirements={requirements} compared={plain ? null : job.compared} />
        {experience ? <Row term="Experience">{experience}</Row> : null}
        <Row term="Languages">
          <ul className="space-y-2.5">
            {requirements.languages.map((language) => {
              const [name, need] = describeNeed(language);
              return (
                <li key={`${name}-${need}`}>
                  <span className="font-medium">{name}</span> <span className="text-fg-muted">{need}.</span>
                  {language.your_level ? <span> Your level is {shortLevel(language.your_level)}.</span> : null}
                  {language.need === "implied" ? null : <Quote>{language.evidence}</Quote>}
                </li>
              );
            })}
            {mentionsFinnish(requirements) ? null : (
              <li className="text-fg-muted">
                {requirements.languages.length ? "Nothing about Finnish." : "The ad names no language, Finnish included."}
              </li>
            )}
          </ul>
        </Row>
        {requirements.conditions.length ? (
          <Row term="Conditions">
            <ul className="space-y-2.5">
              {requirements.conditions.map((condition) => (
                <li key={condition.kind}>
                  <span className="font-medium">{CONDITION_LABELS[condition.kind]}</span>
                  <Quote>{condition.text}</Quote>
                </li>
              ))}
            </ul>
          </Row>
        ) : null}
      </dl>
      {hasLines ? (
        <div className="mt-6 max-w-[80ch] space-y-7 border-t border-line pt-6">
          {job.match ? (
            <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-fg-muted" aria-hidden="true">
              {Object.values(MARKS).map(({ icon: Icon, label, className }) => (
                <li key={label} className="inline-flex items-center gap-1.5">
                  <Icon className={cn("size-3.5", className)} />
                  {label}
                </li>
              ))}
            </ul>
          ) : null}
          <Lines job={job} list="must" title="Must have" />
          <Lines job={job} list="nice" title="Nice to have" />
        </div>
      ) : null}
      <p className="mt-6 text-xs leading-relaxed text-fg-muted">
        Landswell picked this out of the ad with fixed rules, which can miss things. Read the ad
        before you apply.
      </p>
    </Card>
  );
}
