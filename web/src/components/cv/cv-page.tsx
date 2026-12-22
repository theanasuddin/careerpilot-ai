"use client";

import type { ReactNode } from "react";

import { PrintFrame } from "@/components/print/print-frame";
import { Sheet, SheetTop } from "@/components/print/sheet";
import { useApplication } from "@/lib/api/applications";
import type { CvDocument, CvEntry, Profile } from "@/lib/api/client";
import { useCvOnPaper } from "@/lib/api/cvs";
import { useMe } from "@/lib/api/queries";
import { cvName, keysOf, paragraphsOf } from "@/lib/cv";
import { bareLink } from "@/lib/print";

const GREY = "text-[#595959]";

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="mb-[4pt] mt-[12pt] break-after-avoid border-b-[0.5pt] border-[#595959] pb-[2pt] text-[12pt] font-bold leading-tight">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Entry({ entry: { title, place, when, url, lines } }: { entry: CvEntry }) {
  const keys = keysOf(lines.map(({ text }) => text));
  return (
    <div className="mb-[8pt]">
      <div className="break-inside-avoid break-after-avoid">
        <div className="flex items-baseline justify-between gap-[12pt]">
          <h3 className="font-bold">{title}</h3>
          {when ? <p className={`shrink-0 ${GREY}`}>{when}</p> : null}
        </div>
        {place || url ? (
          <p className={GREY}>
            {place}
            {place && url ? <span className="whitespace-pre">{"  |  "}</span> : null}
            {url ? <a href={url}>{bareLink(url)}</a> : null}
          </p>
        ) : null}
      </div>
      {lines.length ? (
        <ul className="mt-[2pt] list-disc pl-[14pt]">
          {lines.map(({ text }, index) => (
            <li key={keys[index]} className="break-inside-avoid pl-[4pt]">
              {text}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

/** A CV on paper. It has the same parts in the same order as the Word file. */
function CvOnPaper({ cv, profile }: { cv: CvDocument; profile: Profile }) {
  const { headline, summary, skills, sections, languages } = cv;
  return (
    <Sheet className="text-[10.5pt] leading-[1.35]">
      <SheetTop profile={profile} headline={headline.text} />
      {summary.text ? (
        <div className="mt-[8pt] space-y-[4pt]">
          {paragraphsOf(summary.text).map((paragraph, index) => (
            <p key={index}>{paragraph}</p>
          ))}
        </div>
      ) : null}
      {skills.length ? (
        <Part title="Skills">
          <p>{skills.join(", ")}</p>
        </Part>
      ) : null}
      {sections.map(({ kind, heading, entries }) => {
        const keys = keysOf(entries.map(({ key }) => key));
        return (
          <Part key={kind} title={heading}>
            {entries.map((entry, index) => (
              <Entry key={keys[index]} entry={entry} />
            ))}
          </Part>
        );
      })}
      {languages.length ? (
        <Part title="Languages">
          <p>{languages.join(", ")}</p>
        </Part>
      ) : null}
    </Sheet>
  );
}

function isEmpty({ skills, sections }: CvDocument): boolean {
  return !skills.length && !sections.length;
}

/** The CV for one job, with the changes that were accepted. */
export function JobCvPage({ applicationId }: { applicationId: string }) {
  const application = useApplication(applicationId);
  const cv = useCvOnPaper(applicationId);
  const me = useMe();
  const queries = [application, cv, me];
  const profile = me.data?.profile;
  return (
    <PrintFrame
      name={application.data && profile ? cvName(profile.full_name, application.data.job.company.name) : null}
      back={`/applications/${applicationId}/cv`}
      backLabel="Back to the CV"
      error={queries.find((query) => query.error)?.error}
      onRetry={() => {
        for (const query of queries) if (query.error) void query.refetch();
      }}
      notReady={cv.data && isEmpty(cv.data) ? "Your profile is still empty, so there's nothing to print." : undefined}
    >
      {cv.data && profile ? <CvOnPaper cv={cv.data} profile={profile} /> : null}
    </PrintFrame>
  );
}

/** The whole profile as a CV, for no job in particular. */
export function ProfileCvPage() {
  const cv = useCvOnPaper(null);
  const me = useMe();
  const profile = me.data?.profile;
  return (
    <PrintFrame
      name={profile ? cvName(profile.full_name) : null}
      back="/documents"
      backLabel="Back to documents"
      error={cv.error ?? me.error}
      onRetry={() => {
        for (const query of [cv, me]) if (query.error) void query.refetch();
      }}
      notReady={cv.data && isEmpty(cv.data) ? "Your profile is still empty, so there's nothing to print." : undefined}
    >
      {cv.data && profile ? <CvOnPaper cv={cv.data} profile={profile} /> : null}
    </PrintFrame>
  );
}
