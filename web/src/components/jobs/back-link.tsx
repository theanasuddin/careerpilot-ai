"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import { useClientValue } from "@/components/ui/use-client-value";

/** Where someone was looking at jobs before they opened one. Every page with jobs sets it. */
export const JOB_BACK_KEY = "cp:job-back";

const readBack = () => sessionStorage.getItem(JOB_BACK_KEY) ?? "/jobs";

/** The page to go back to from a job, with its filters. */
export function useJobBack(): string {
  return useClientValue(readBack, "/jobs");
}

const PLACES = [
  ["/agent/", "the agent"],
  ["/today", "today"],
  ["/applications/", "your application"],
] as const;

export function JobBackLink() {
  const href = useJobBack();
  const place = PLACES.find(([start]) => href.startsWith(start))?.[1] ?? "jobs";
  return (
    <Link
      href={href}
      className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
    >
      <ArrowLeft className="size-4" aria-hidden="true" />
      Back to {place}
    </Link>
  );
}
