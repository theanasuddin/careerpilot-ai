"use client";

import { PrintFrame } from "@/components/print/print-frame";
import { Sheet, SheetTop } from "@/components/print/sheet";
import { useApplication } from "@/lib/api/applications";
import { useMe } from "@/lib/api/queries";
import { useTexts } from "@/lib/api/texts";
import { letterName } from "@/lib/letters";
import { longDate } from "@/lib/print";

/** An approved letter on paper. It has the same parts in the same order as the Word file. */
export function LetterPage({ applicationId }: { applicationId: string }) {
  const application = useApplication(applicationId);
  const texts = useTexts(applicationId);
  const me = useMe();
  const job = application.data?.job;
  const profile = me.data?.profile;
  const letter = texts.data?.letter;
  const notReady = !letter
    ? "There's no letter for this job yet."
    : letter.approved_at
      ? undefined
      : "This letter isn't approved yet. Approve it on the page of the application, and then you can print it.";

  return (
    <PrintFrame
      name={job && profile ? letterName(profile.full_name, job.company.name) : null}
      back={`/applications/${applicationId}`}
      error={application.error ?? texts.error ?? me.error}
      onRetry={() => {
        for (const query of [application, texts, me]) if (query.error) void query.refetch();
      }}
      notReady={texts.data ? notReady : undefined}
    >
      {job && profile && letter ? (
        <Sheet>
          <SheetTop profile={profile} />
          <div className="mt-[20pt] space-y-[9pt]">
            <p>{longDate(new Date())}</p>
            <p>
              {job.company.name}
              <br />
              <strong>{job.title}</strong>
            </p>
            {letter.body.split(/\n{2,}/).map((paragraph, index) => (
              <p key={index} className="whitespace-pre-line">
                {paragraph}
              </p>
            ))}
          </div>
        </Sheet>
      ) : null}
    </PrintFrame>
  );
}
