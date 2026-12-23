"use client";

import { Download, LoaderCircle, Printer } from "lucide-react";

import { Button } from "@/components/ui/button";
import { buttonClasses } from "@/components/ui/button-classes";
import { Problem } from "@/components/ui/problem";
import { useDownloadCv } from "@/lib/api/cvs";

/** Ways to take a CV along: the one for a job, or the whole profile when there's no job. */
export function CvExports({ applicationId, name }: { applicationId: string | null; name: string }) {
  const word = useDownloadCv(applicationId, name);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="secondary" disabled={word.isPending} onClick={() => word.mutate()}>
          {word.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Download aria-hidden="true" />}
          Download for Word
        </Button>
        <a
          href={applicationId === null ? "/print/cv" : `/print/cv/${applicationId}`}
          target="_blank"
          rel="noopener"
          className={buttonClasses("secondary", "sm")}
        >
          <Printer aria-hidden="true" />
          Print or save as PDF
          <span className="sr-only">(opens in a new tab)</span>
        </a>
      </div>
      <Problem error={word.error} />
    </div>
  );
}
