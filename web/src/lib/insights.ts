import type { Market } from "@/lib/api/client";
import { filtersToSearch, NO_FILTERS } from "@/lib/jobs";
import { languageName } from "@/lib/languages";

/** "1 job", "57 jobs". */
export function jobsCount(count: number): string {
  return `${count.toLocaleString("en")} ${count === 1 ? "job" : "jobs"}`;
}

/** "less than a day", "a day", "9 days". */
export function days(count: number): string {
  if (count === 0) return "less than a day";
  return count === 1 ? "a day" : `${count.toLocaleString("en")} days`;
}

export function moreMatches(count: number): string {
  return `${count.toLocaleString("en")} more strong ${count === 1 ? "match" : "matches"}`;
}

/** What learning a language would change, in a sentence. */
export function languageSentence({ code, jobs, strong }: Market["languages"][number]): string {
  const more = `Fluent ${languageName(code)} would bring ${jobs === 1 ? "one more job" : `${jobs.toLocaleString("en")} more jobs`} within your reach`;
  if (!strong) return `${more}.`;
  if (jobs === 1) return `${more}, and it's a strong match.`;
  if (strong === 1) return `${more}, one of them a strong match.`;
  return `${more}, ${strong === jobs ? "all" : strong.toLocaleString("en")} of them strong matches.`;
}

/** The list behind a number on the Insights page. */
export function jobsAsking(skill: string): string {
  return `/jobs${filtersToSearch({ ...NO_FILTERS, skill: [skill], within_reach: true })}`;
}
