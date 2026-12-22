import type { Job, JobSkill, JobSummary, Requirements } from "@/lib/api/client";

type LanguageNeed = Requirements["languages"][number];
type Condition = Requirements["conditions"][number];

export type Tone = "warning" | "success" | "muted";

/** The Finnish chip on a job. Null when the ad says nothing about Finnish. */
export function finnishChip(verdict: JobSummary["finnish"]): { label: string; tone: Tone } | null {
  switch (verdict) {
    case "required":
      return { label: "Finnish needed", tone: "warning" };
    case "likely":
      return { label: "Finnish probably needed", tone: "warning" };
    case "plus":
      return { label: "Finnish a plus", tone: "muted" };
    case "not_required":
      return { label: "No Finnish needed", tone: "success" };
    default:
      return null;
  }
}

function anyOf(names: string[]): string {
  return names.length < 2 ? (names[0] ?? "") : `${names.slice(0, -1).join(", ")} or ${names.at(-1)}`;
}

/** "English", "needed" */
export function describeNeed({ names, need }: Pick<LanguageNeed, "names" | "need">): [string, string] {
  const words = {
    required: "needed",
    plus: "a plus",
    not_required: "not needed",
    implied: "probably needed, as the ad is written in it",
  };
  return [anyOf(names), words[need]];
}

export function mentionsFinnish(requirements: Requirements): boolean {
  return requirements.languages.some((language) => language.names.includes("Finnish"));
}

export const CONDITION_LABELS: Record<Condition["kind"], string> = {
  clearance: "Security clearance",
  citizenship: "Citizenship",
  right_to_work: "Right to work",
  no_support: "No visa support",
  support: "Help with visa or moving",
};

const LEVELS: Record<NonNullable<JobSummary["seniority"]>, string> = {
  intern: "Internship",
  junior: "Junior",
  mid: "Mid-level",
  senior: "Senior",
  lead: "Lead",
};

/** "Senior, 5 years or more". Null when the ad gives neither. */
export function experienceLabel({ seniority, years }: Pick<JobSummary, "seniority" | "years">): string | null {
  const parts: string[] = [];
  if (seniority) parts.push(LEVELS[seniority]);
  if (years) parts.push(years === 1 ? "a year or more" : `${years} years or more`);
  if (!parts.length) return null;
  const text = parts.join(", ");
  return text[0].toUpperCase() + text.slice(1);
}

/** "You have 5 of these 8." Null when there is nothing to count. */
export function skillCount(skills: JobSkill[]): string | null {
  if (!skills.length) return null;
  const have = skills.filter((skill) => skill.have).length;
  if (have === skills.length) return skills.length === 1 ? "It's on your profile." : "All of them are on your profile.";
  if (have === 0) return skills.length === 1 ? "It isn't on your profile." : "None of them are on your profile.";
  return `You have ${have} of these ${skills.length}.`;
}

type Line = { text: string; original: string | null };

/**
 * The ad's own requirement lines, in English when there's a translation. The API sends the
 * English lines in the same order, or none at all.
 */
export function requirementLines(job: Pick<Job, "requirements" | "english">, list: "must" | "nice"): Line[] {
  const lines = job.requirements?.[list] ?? [];
  const english = job.english?.[list] ?? [];
  if (english.length !== lines.length) return lines.map(({ text }) => ({ text, original: null }));
  return lines.map(({ text }, index) => ({ text: english[index], original: text }));
}
