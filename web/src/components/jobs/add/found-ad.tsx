"use client";

import { ArrowLeft, ArrowUpRight, Pencil } from "lucide-react";
import Link from "next/link";
import { useCallback, useId, useMemo, useState, type ReactNode, type Ref } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { Segmented } from "@/components/ui/segmented";
import { pageAt, toFacts } from "@/lib/adding";
import type { FoundAd as Ad, JobFactsInput, JobSummary } from "@/lib/api/client";
import { postedPhrase } from "@/lib/jobs";

import { FactsForm } from "../facts-form";
import { JobAd } from "../job-ad";

/** What's in an ad, to check before the job is added. The ad's own text stands beside it. */
export function FoundAd({
  ad,
  url,
  source,
  same,
  copiedBy,
  pictures,
  toBoard,
  adding,
  onAdd,
  onChangeText,
  onBack,
  back,
  heading,
}: {
  ad: Ad;
  url: string | null;
  /** "From futurice.com" */
  source: string;
  /** A job that's here already and is probably this one. */
  same: JobSummary | null;
  /** The model that copied the words out of a picture. */
  copiedBy: string | null;
  pictures: File[];
  toBoard: boolean;
  /** It's in, and its page is about to open. */
  adding: boolean;
  onAdd: (facts: JobFactsInput) => Promise<unknown>;
  onChangeText: () => void;
  onBack: () => void;
  /** Where that leads: "Start again" */
  back: string;
  heading?: Ref<HTMLHeadingElement>;
}) {
  const id = useId();
  const facts = useMemo(() => toFacts(ad, url), [ad, url]);

  return (
    <section aria-labelledby={id} className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="space-y-1">
          <h2 ref={heading} id={id} tabIndex={-1} className="text-xl font-semibold tracking-tight text-fg outline-none">
            Check what we found
          </h2>
          <p className="text-sm text-fg-muted">{source}. Correct what&apos;s wrong and fill in what&apos;s missing.</p>
        </div>
        <Button variant="secondary" size="sm" onClick={onBack}>
          <ArrowLeft aria-hidden="true" />
          {back}
        </Button>
      </header>

      <Notes>
        {same ? (
          <CheckNote className="text-sm!">
            You may have this one already:{" "}
            <Link href={`/jobs/${same.id}`} className="font-medium underline underline-offset-4">
              {same.title} at {same.company.name}
            </Link>
            , posted {postedPhrase(same.listed_at)}.
          </CheckNote>
        ) : null}
        {ad.closed ? (
          <CheckNote className="text-sm!">
            This job doesn&apos;t seem to be open any more. You can still add it, say because you&apos;ve applied.
          </CheckNote>
        ) : null}
        {copiedBy ? (
          <CheckNote className="text-sm!">
            A model ({copiedBy}) copied the words from your {pictures.length > 1 ? "pictures" : "picture"}. It can
            misread one, so compare names, numbers and dates.
          </CheckNote>
        ) : null}
      </Notes>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-start">
        <Card aria-label="The job">
          <FactsForm
            facts={facts}
            said={{ closes_on: ad.closing_text, salary: ad.salary_text }}
            inAd
            submitLabel={toBoard ? "Add to your board" : "Add this job"}
            pendingLabel="Adding"
            busy={adding}
            onSubmit={onAdd}
            beside={<p className="text-xs text-fg-muted">Only you will see it.</p>}
          />
        </Card>
        <TheAd ad={ad} url={url} pictures={pictures} onChangeText={onChangeText} />
      </div>
    </section>
  );
}

function Notes({ children }: { children: ReactNode }) {
  return <div className="flex flex-col items-start gap-3 empty:hidden">{children}</div>;
}

function TheAd({
  ad,
  url,
  pictures,
  onChangeText,
}: {
  ad: Ad;
  url: string | null;
  pictures: File[];
  onChangeText: () => void;
}) {
  const id = useId();
  const [shown, setShown] = useState<"text" | "picture">("text");
  return (
    <section
      aria-labelledby={id}
      className="overflow-hidden rounded-xl bg-surface/50 ring-1 ring-line lg:sticky lg:top-6 lg:flex lg:max-h-[calc(100dvh-3rem)] lg:flex-col"
    >
      <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line px-5 py-3 md:px-6">
        <h3 id={id} className="font-semibold text-fg">
          The ad
        </h3>
        <div className="flex flex-wrap items-center gap-2">
          {pictures.length ? (
            <Segmented
              name={`${id}-shown`}
              label="What to compare with"
              options={[
                { value: "text", label: "Text" },
                { value: "picture", label: pictures.length > 1 ? "Pictures" : "Picture" },
              ]}
              value={shown}
              onChange={setShown}
            />
          ) : null}
          {url ? (
            <a
              href={pageAt(url)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-sm text-fg-muted hover:text-fg"
            >
              Open
              <ArrowUpRight className="size-4" aria-hidden="true" />
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          ) : null}
          <Button variant="ghost" size="sm" onClick={onChangeText}>
            <Pencil aria-hidden="true" />
            Change the text
          </Button>
        </div>
      </header>
      <div
        role="group"
        aria-labelledby={id}
        tabIndex={0}
        className="px-5 py-5 [scrollbar-width:thin] md:px-6 lg:min-h-0 lg:flex-1 lg:overflow-y-auto"
      >
        {shown === "picture" ? (
          <div className="space-y-4">
            {pictures.map((picture, index) => (
              <Picture key={index} file={picture} alt={`Picture ${index + 1} of the ad`} />
            ))}
          </div>
        ) : (
          <JobAd html={ad.html} />
        )}
      </div>
    </section>
  );
}

function Picture({ file, alt }: { file: File; alt: string }) {
  const show = useCallback(
    (picture: HTMLImageElement) => {
      const address = URL.createObjectURL(file);
      picture.src = address;
      return () => URL.revokeObjectURL(address);
    },
    [file],
  );
  // It never leaves the browser, so there's nothing to make smaller.
  // eslint-disable-next-line @next/next/no-img-element
  return <img ref={show} alt={alt} className="block w-full rounded-sm ring-1 ring-line" />;
}
