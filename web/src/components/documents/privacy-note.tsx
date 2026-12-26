import { ChevronRight, LockKeyhole } from "lucide-react";
import Link from "next/link";

/** Who gets to see a CV. Keep it true: it describes storage.py, own_sections.py, redact.py,
 * meaning.py, explain.py, the letters, the changes for one job and the model providers. */
export function PrivacyNote() {
  return (
    <details className="group rounded-xl bg-surface/50 text-sm ring-1 ring-line">
      <summary className="flex cursor-pointer list-none items-center gap-3 rounded-xl p-4 font-medium text-fg md:px-6 [&::-webkit-details-marker]:hidden">
        <LockKeyhole className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
        Who can see your CV
        <ChevronRight
          className="ml-auto size-4 shrink-0 text-fg-muted transition-transform group-open:rotate-90"
          aria-hidden="true"
        />
      </summary>
      <div className="space-y-3 px-4 pb-5 leading-relaxed text-fg-muted md:px-6">
        <p>
          The file and its text are stored with Supabase in Ireland, in a private folder. No other
          user can open them.
        </p>
        <p>
          To sort the text into jobs, studies and skills, Landswell sends it to a language model.
          Email addresses, phone numbers, links, birth dates and Finnish identity codes are taken out
          first, and so is what stands under a heading such as Interests, References or Military
          service. Your name and the rest of the text are sent.
        </p>
        <p>
          The model runs at Groq in the US. When Groq is busy, one at Cloudflare does the work.
          Neither uses your CV to train models. Groq is set to keep nothing from the request, and
          Cloudflare drops it when it&apos;s no longer needed.
        </p>
        <p>
          To compare jobs with your profile, a model at Cloudflare turns your job titles, summary,
          experience and skills into a list of numbers. Your name, contact details, employers and
          schools stay out of that text, unless you mention them in the summary or in what you did.
        </p>
        <p>
          When you ask for a match in words, a cover letter or changes to your CV, your experience,
          studies, skills and languages go to a model together with the ad. It&apos;s at Groq or
          Cloudflare, or it&apos;s the one you&apos;ve picked in your settings. What you say about the job goes
          along with them. Your name and contact details don&apos;t.
        </p>
        <p>
          Deleting a CV here deletes the file, its text and the draft. What you saved to your profile
          stays until you change it there. The{" "}
          <Link href="/privacy" className="text-fg underline decoration-field underline-offset-4 hover:text-accent-text">
            privacy page
          </Link>{" "}
          has the rest.
        </p>
      </div>
    </details>
  );
}
