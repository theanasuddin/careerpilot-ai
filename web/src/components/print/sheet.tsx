import { Fragment, type ReactNode } from "react";

import type { Profile } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { contactLine } from "@/lib/print";

/** One sheet of paper: A4 on a screen that has room for it, and exactly the page when printed. */
export function Sheet({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <article
      className={cn(
        "sheet mx-auto w-full max-w-[21cm] px-6 py-8 shadow-xl ring-1 ring-line [overflow-wrap:anywhere] sm:min-h-[29.7cm] sm:px-[2.4cm] sm:py-[2cm] print:min-h-0 print:max-w-none print:px-[2.4cm] print:py-[2cm] print:shadow-none print:ring-0",
        className,
      )}
    >
      {children}
    </article>
  );
}

/** Who it's from, and how to reach them. The API's word.py writes the same. */
export function SheetTop({ profile, headline }: { profile: Profile; headline?: string }) {
  const contact = contactLine(profile);
  return (
    <header>
      {profile.full_name ? <p className="text-[18pt] font-bold leading-tight">{profile.full_name}</p> : null}
      {headline ? <p className="mt-[2pt] text-[12pt]">{headline}</p> : null}
      {contact.length ? (
        <p className="mt-[2pt] text-[9.5pt] text-[#595959]">
          {contact.map(({ text, href }, index) => (
            <Fragment key={`${text}-${index}`}>
              {index ? <span className="whitespace-pre">{"  |  "}</span> : null}
              {/* Nobody wants half a phone number at the end of a line. */}
              <span className="inline-block">{href ? <a href={href}>{text}</a> : text}</span>
            </Fragment>
          ))}
        </p>
      ) : null}
    </header>
  );
}
