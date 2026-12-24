"use client";

import { FileUser } from "lucide-react";
import Link from "next/link";

import { NoticedLink } from "@/components/profile/noticed-link";
import { Dotted } from "@/components/ui/dotted";
import { useApplications } from "@/lib/api/applications";
import type { Application, CvStanding } from "@/lib/api/client";
import { useDownloadCv } from "@/lib/api/cvs";
import { useProfile } from "@/lib/api/queries";
import { cvName } from "@/lib/cv";
import { postedPhrase } from "@/lib/jobs";

import { FileButtons } from "./file-buttons";

type WithCv = Application & { cv: CvStanding };

function Standing({ cv: { state, at } }: { cv: CvStanding }) {
  if (state === "writing") return "Being read next to the ad right now";
  if (state === "open") return "Has suggestions you haven't decided on";
  return (
    <>
      <span className="font-medium text-success">Ready</span>, last changed {postedPhrase(at)}
    </>
  );
}

/** What someone's profile says as a CV, in general and for the jobs they got it ready for. */
export function CvList() {
  const { data: applications } = useApplications();
  const { data: profile } = useProfile();
  const download = useDownloadCv(null, cvName(profile?.full_name ?? null));
  if (!applications || !profile || !(profile.items.length || profile.skills.length)) return null;
  const cvs = applications.items
    .filter((application): application is WithCv => application.cv !== null)
    .toSorted((a, b) => b.cv.at.localeCompare(a.cv.at));

  return (
    <section aria-labelledby="job-cvs-title" className="space-y-3">
      <h2 id="job-cvs-title" className="text-lg font-semibold text-fg">
        CVs from your profile
      </h2>
      <ul className="space-y-3">
        <li className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-xl bg-surface/50 p-4 ring-1 ring-line md:px-5">
          <div className="flex min-w-0 items-start gap-4">
            <FileUser className="mt-0.5 size-5 shrink-0 text-fg-muted" aria-hidden="true" />
            <div className="min-w-0 space-y-1">
              <h3 className="font-semibold leading-snug text-fg">For any job</h3>
              <p className="text-sm text-fg-muted">Everything on your profile, in the order it has there</p>
            </div>
          </div>
          <FileButtons download={download}>
            <NoticedLink />
          </FileButtons>
        </li>
        {cvs.map(({ id, job, cv }) => (
          <li
            key={id}
            className="group relative flex items-start gap-4 rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5"
          >
            <FileUser className="mt-0.5 size-5 shrink-0 text-fg-muted" aria-hidden="true" />
            <div className="min-w-0 space-y-1">
              <h3 className="font-semibold leading-snug text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
                <Link href={`/applications/${id}/cv`} className="after:absolute after:inset-0 after:rounded-xl">
                  {job.title}
                </Link>
              </h3>
              <Dotted className="text-sm text-fg-muted">
                {job.company.name}
                <Standing cv={cv} />
              </Dotted>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
