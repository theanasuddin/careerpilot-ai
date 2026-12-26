"use client";

import { ArrowUpRight, LoaderCircle, Printer } from "lucide-react";
import Link from "next/link";
import { useId } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Problem } from "@/components/ui/problem";
import { countOf } from "@/lib/agent";
import type { Preparation } from "@/lib/api/client";
import { useDownloadPapers } from "@/lib/api/interviews";

const JOB_MARKET_FINLAND = "https://tyomarkkinatori.fi/en/henkiloasiakkaat/tyonhaku/vinkkeja-tyonhakuun";

/** What to have on paper when they meet in person, and all of it in one file to print. */
export function TakeAlongCard({
  applicationId,
  papers,
  inFinland,
}: {
  applicationId: string;
  papers: NonNullable<Preparation["take_along"]>;
  inFinland: boolean;
}) {
  const titleId = useId();
  const print = useDownloadPapers(applicationId);
  return (
    <Card aria-labelledby={titleId} className="space-y-4">
      <CardHeader
        id={titleId}
        title="What to take along"
        description="Your letter, your CV, your certificates from work and studies, and samples of what you've made."
        alone
      />
      {papers.length ? (
        <ul className="space-y-2 text-sm leading-relaxed">
          {papers.map(({ id, label, pages }) => (
            <li key={id} className="flex items-baseline justify-between gap-4">
              <Link
                href={`/documents/attachments/${id}`}
                className="min-w-0 text-fg underline-offset-4 [overflow-wrap:anywhere] hover:underline"
              >
                {label}
              </Link>
              <span className="shrink-0 text-xs text-fg-muted">{countOf(pages, "page")}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm leading-relaxed text-fg-muted">
          You have no certificates here yet.{" "}
          <Link
            href="/documents#attachments"
            className="font-medium text-accent-text underline-offset-4 hover:underline"
          >
            Add them to your documents
          </Link>
          , and they come along from then on.
        </p>
      )}
      {inFinland ? (
        <a
          href={JOB_MARKET_FINLAND}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-xs text-fg-muted underline underline-offset-4 hover:text-fg"
        >
          Job Market Finland says so
          <ArrowUpRight className="size-3" aria-hidden="true" /> <span className="sr-only">(opens in a new tab)</span>
        </a>
      ) : null}
      <div className="space-y-2 border-t border-line pt-4">
        <Button variant="secondary" className="w-full" disabled={print.isPending} onClick={() => print.mutate()}>
          {print.isPending ? (
            <LoaderCircle className="animate-spin" aria-hidden="true" />
          ) : (
            <Printer aria-hidden="true" />
          )}
          All of it to print (PDF)
        </Button>
        <p className="text-xs leading-relaxed text-fg-muted">
          The page for the day comes first, then your letter once you&apos;ve approved it, your CV
          {papers.length ? " and these documents" : ""}.
        </p>
        <Problem error={print.error} />
      </div>
    </Card>
  );
}
