import type { Company } from "@/lib/api/client";
import { countOf } from "@/lib/agent";
import { filtersToSearch, NO_FILTERS } from "@/lib/jobs";

const DAY = 24 * 60 * 60 * 1000;

const SYSTEMS: Record<string, string> = {
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  recruitee: "Recruitee",
  teamtailor: "Teamtailor",
};

/** The system an employer keeps its job board on, the way it writes itself. */
export function systemName(ats: string): string {
  return SYSTEMS[ats] ?? ats;
}

/** All its open jobs, also those outside someone's places. */
export function jobsAtHref(company: Pick<Company, "slug">): string {
  return `/jobs${filtersToSearch({ ...NO_FILTERS, company: [company.slug], places: "all" })}`;
}

/** "9 jobs", or since when we couldn't read them. Boards are read every four hours, so after a day
 * something is wrong. */
export function boardLabel(company: Pick<Company, "open_jobs" | "last_success_at">, now: number = Date.now()): string {
  if (!company.last_success_at) return "Not read yet";
  const read = new Date(company.last_success_at);
  if (now - read.getTime() > DAY) {
    return `Not read since ${read.toLocaleDateString("en-GB", { day: "numeric", month: "long" })}`;
  }
  return company.open_jobs ? countOf(company.open_jobs, "job") : "No jobs now";
}
