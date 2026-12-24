"use client";

import { LoaderCircle } from "lucide-react";
import Link from "next/link";

import { useNextRound, usePicks } from "@/lib/api/queries";
import { daysUntil, isoDay } from "@/lib/applications";

/** "tomorrow at 7:00" */
export function whenLabel(date: Date, now: Date = new Date()): string {
  const day = daysUntil(isoDay(date), now) === 0 ? "today" : "tomorrow";
  return `${day} at ${date.getHours()}:${String(date.getMinutes()).padStart(2, "0")}`;
}

/** When the first picks come, or the next ones after a day without any. */
export function NextPicks() {
  const { data: next } = useNextRound();
  const underWay = next?.at === null;
  // They're on this page as soon as they're there.
  usePicks({ every: underWay ? 5_000 : false });
  if (!next) return null;
  if (!next.at) {
    return (
      <p className="flex items-start gap-2.5 text-sm leading-relaxed text-fg-muted" role="status">
        <LoaderCircle className="mt-0.5 size-4 shrink-0 animate-spin text-accent-text" aria-hidden="true" />
        <span>
          Picking today&apos;s jobs for you. That takes a minute or two, and then they&apos;re here
          {next.by_email ? " and in your inbox" : ""}.
        </span>
      </p>
    );
  }
  return (
    <p className="text-sm leading-relaxed text-fg-muted">
      The next picks come {whenLabel(new Date(next.at))}, here{next.by_email ? " and by email" : ""}.{" "}
      <Link href="/settings#emails" className="font-medium text-accent-text underline-offset-4 hover:underline">
        Change the hour
      </Link>
    </p>
  );
}
