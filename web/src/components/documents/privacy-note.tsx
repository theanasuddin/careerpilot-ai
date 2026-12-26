import { ChevronRight, LockKeyhole } from "lucide-react";
import Link from "next/link";

/** Who gets to see a CV and the other documents. Keep it true: it describes storage.py,
 * own_sections.py, redact.py, attachments/reader.py, meaning.py, explain.py, the letters and their
 * stories, the changes for one job and the model providers. */
export function PrivacyNote() {
  return (
    <details className="group rounded-xl bg-surface/50 text-sm ring-1 ring-line">
      <summary className="flex cursor-pointer list-none items-center gap-3 rounded-xl p-4 font-medium text-fg md:px-6 [&::-webkit-details-marker]:hidden">
        <LockKeyhole className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
        Who can see your documents
        <ChevronRight
          className="ml-auto size-4 shrink-0 text-fg-muted transition-transform group-open:rotate-90"
          aria-hidden="true"
        />
      </summary>
      <div className="space-y-3 px-4 pb-5 leading-relaxed text-fg-muted md:px-6">
        <p>
          Your files and the text in them are stored with Supabase in Ireland, in a private folder. No other
          user can open them.
        </p>
        <p>
          To sort the text of a CV into jobs, studies and skills, Landswell sends it to a language model.
          Email addresses, phone numbers, links, birth dates and Finnish identity codes are taken out
          first, and so is what stands under a heading such as Interests, References or Military
          service. Your name and the rest of the text are sent.
        </p>
        <p>
          Rules sort certificates, diplomas and the like. A model only reads the first page or two of one,
          without your name, when they can&apos;t tell what it is. Scans, photos, letters of reference and
          anything with a personal identity code in it go to no model.
        </p>
        <p>
          The models run at Groq in the US. When Groq is busy, one at Cloudflare does the work.
          Neither trains models with your documents. Groq is set to keep nothing from the request, and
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
          along with them, and for a letter so does one piece from &quot;More about you&quot; when it has to do
          with the job. Your name and contact details don&apos;t.
        </p>
        <p>
          Deleting a CV or another document here deletes the file and its text. What you saved to your
          profile stays until you change it there. The{" "}
          <Link href="/privacy" className="text-fg underline decoration-field underline-offset-4 hover:text-accent-text">
            privacy page
          </Link>{" "}
          has the rest.
        </p>
      </div>
    </details>
  );
}
