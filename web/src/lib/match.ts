import type {
  Breakdown,
  FeedbackInput,
  Job,
  JobSkill,
  Match,
  RatingReport,
  Ratings,
  RequirementLine,
  Scoring,
} from "@/lib/api/client";

export type Strength = Match["strength"];
export type Verdict = FeedbackInput["verdict"];
export type Reason = NonNullable<FeedbackInput["reasons"]>[number];
export type Part = Breakdown["parts"][number]["part"];
export type Met = NonNullable<RequirementLine["met"]>;
export type Rating = NonNullable<Ratings["jobs"][number]["rating"]>;
export type Way = RatingReport["ways"][number]["name"];

export const STRENGTH_WORDS: Record<Strength, string> = {
  strong: "Strong",
  possible: "Possible",
  weak: "Weak",
};

/** The word carries the meaning and the shade supports it. Red is for buttons and links only. */
export const STRENGTH_TONES: Record<Strength, string> = {
  strong: "text-fg",
  possible: "text-fg/80",
  weak: "text-fg-muted",
};

export const PART_LABELS: Record<Part, string> = {
  skills: "Skills",
  experience: "Experience",
  role: "Kind of work",
  languages: "Languages",
  place: "Place",
  education: "Education",
};

export const PARTS = Object.keys(PART_LABELS) as Part[];

export const REASONS: { value: Reason; label: string }[] = [
  { value: "work", label: "The kind of work" },
  { value: "level", label: "The level" },
  { value: "skills", label: "The skills" },
  { value: "language", label: "The language" },
  { value: "place", label: "The place" },
  { value: "employer", label: "The employer" },
];

export const RATINGS: { value: Rating; label: string; key: string }[] = [
  { value: "strong", label: "I'd apply", key: "1" },
  { value: "possible", label: "Maybe", key: "2" },
  { value: "none", label: "Not for me", key: "3" },
];

export const WAY_LABELS: Record<Way, string> = {
  score: "The score",
  other_model: "The score, with another embedding model",
  without_meaning: "The score, without comparing meaning",
  meaning: "Comparing meaning only",
  other_meaning: "Comparing meaning only, another model",
  keywords: "A search for your titles and skills",
};

/** Whole percentages that add up to 100, whatever the weights add up to. */
export function shares(weights: Scoring["weights"]): Record<Part, number> {
  const total = PARTS.reduce((sum, part) => sum + weights[part], 0);
  const exact = PARTS.map((part) => ({ part, value: total ? (100 * weights[part]) / total : 0 }));
  const result = Object.fromEntries(exact.map(({ part, value }) => [part, Math.floor(value)])) as Record<Part, number>;
  let missing = total ? 100 - PARTS.reduce((sum, part) => sum + result[part], 0) : 0;
  for (const { part } of exact.toSorted((a, b) => (b.value % 1) - (a.value % 1))) {
    if (missing <= 0) break;
    result[part] += 1;
    missing -= 1;
  }
  return result;
}

/** The place of the next job that has no rating, looking on from `from` and then from the start. */
export function nextUnrated(jobs: Pick<Ratings["jobs"][number], "rating">[], from: number): number | null {
  const later = jobs.findIndex((job, index) => index > from && !job.rating);
  if (later !== -1) return later;
  const earlier = jobs.findIndex((job, index) => index < from && !job.rating);
  return earlier === -1 ? null : earlier;
}

/** The ad alone, for someone who shouldn't see yet what Landswell makes of it. */
export function withoutComparison(job: Job): Job {
  const skills = (list: JobSkill[]) => list.map((skill) => ({ ...skill, have: false, through: null }));
  const lines = (list: RequirementLine[]) => list.map((line) => ({ ...line, met: null, facts: [] }));
  const found = job.requirements;
  return {
    ...job,
    match: null,
    breakdown: null,
    explanation: null,
    skills: skills(job.skills),
    requirements: found && {
      ...found,
      must: lines(found.must),
      nice: lines(found.nice),
      must_skills: skills(found.must_skills),
      nice_skills: skills(found.nice_skills),
      mentioned_skills: skills(found.mentioned_skills),
      languages: found.languages.map((language) => ({ ...language, your_level: null })),
    },
  };
}
