import { Play } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Logo } from "@/components/brand/logo";
import { OpenDemo } from "@/components/demo/open-demo";
import { ExampleMatch } from "@/components/landing/example-match";
import { HowItWorks } from "@/components/landing/how-it-works";
import { LiveNumbers } from "@/components/landing/live-numbers";
import { NeverDoes } from "@/components/landing/never-does";
import { JsonLd } from "@/components/seo/json-ld";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { ButtonLink } from "@/components/ui/button";
import { Glow } from "@/components/ui/glow";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import { ABOUT, AUTHOR, publicPage, REPOSITORY, SITE } from "@/lib/site";

const linkClasses = "text-fg underline decoration-dotted underline-offset-4 hover:text-accent-text";

export const metadata: Metadata = publicPage("/", "Landswell: AI job search for tech roles in Finland", ABOUT);

const AUTHOR_DATA = { "@type": "Person", "@id": `${AUTHOR.url}/#person`, ...AUTHOR };
const WHAT_IT_IS = {
  "@graph": [
    { "@type": "WebSite", "@id": `${SITE}/#site`, name: "Landswell", url: `${SITE}/`, inLanguage: "en" },
    {
      "@type": "WebApplication",
      "@id": `${SITE}/#app`,
      name: "Landswell",
      url: `${SITE}/`,
      description: ABOUT,
      applicationCategory: "BusinessApplication",
      operatingSystem: "Any",
      browserRequirements: "Needs JavaScript",
      image: `${SITE}/opengraph-image.png`,
      isAccessibleForFree: true,
      offers: { "@type": "Offer", price: 0, priceCurrency: "EUR" },
      author: AUTHOR_DATA,
      sameAs: REPOSITORY,
      featureList: [
        "Openings from employers' own job boards, read every four hours",
        "A score against your CV, with the reasons",
        "Cover letters, answers and a CV for each job, held to what's on your profile",
        "Letters in five tones, or in the way you write yourself",
        "A board for your applications",
        "Likely questions for each interview, with what on your profile answers them, and practice",
      ],
    },
  ],
};

function Author() {
  return (
    <a href={AUTHOR.url} className={linkClasses}>
      {AUTHOR.name}
    </a>
  );
}

export default function LandingPage() {
  return (
    <div className="relative isolate min-h-dvh overflow-x-clip">
      <JsonLd data={WHAT_IT_IS} />
      <Glow />
      <header className="mx-auto flex max-w-5xl items-center justify-between px-5 py-6 md:px-10">
        <Logo />
        <div className="flex items-center gap-2">
          <ThemeMenu align="end" className="max-sm:hidden" />
          <ButtonLink href="/sign-in" variant="secondary" size="sm">
            Sign in
          </ButtonLink>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-5 md:px-10">
        <section className="grid items-center gap-14 pb-14 pt-10 md:grid-cols-[1.15fr_1fr] md:gap-16 md:pb-20 md:pt-16">
          <div className="space-y-6">
            <h1 className="text-4xl font-bold tracking-tight md:text-5xl">Find the jobs worth applying to</h1>
            <p className="max-w-prose text-base leading-relaxed text-fg-muted md:text-lg">
              Landswell reads employers&apos; job boards every four hours, scores each opening
              against your CV and tells you why it fits or doesn&apos;t. When one looks right, it
              helps you write the application and get ready for the interview.
            </p>
            <p className="max-w-prose text-sm text-fg-muted">
              Made for software, data and AI roles in Finland and the rest of Europe.
            </p>
            <div className="space-y-3 pt-2">
              <div className="flex flex-wrap items-start gap-3">
                <OpenDemo>Try the demo</OpenDemo>
                <ButtonLink href="/film" variant="secondary">
                  <Play aria-hidden="true" />
                  Watch the film
                </ButtonLink>
              </div>
              <p className="max-w-prose text-sm text-fg-muted">
                The demo needs no account. You look around as Mira, a made-up developer, and the open
                jobs are real. The film shows you the same in 100 seconds.
              </p>
            </div>
          </div>
          <ExampleMatch />
        </section>

        <Suspense>
          <LiveNumbers />
        </Suspense>
        <HowItWorks />
        <NeverDoes />

        <section aria-labelledby="see-for-yourself" className="pb-24 pt-4">
          <div className="relative">
            <HairlineFrame />
            <div className="space-y-6 rounded-xl bg-surface/60 p-6 shadow-sm ring-1 ring-line md:p-10">
              <div className="max-w-xl space-y-3">
                <h2 id="see-for-yourself" className="text-2xl font-bold tracking-tight">
                  See it in the middle of a job search
                </h2>
                <p className="leading-relaxed text-fg-muted">
                  Mira has an offer to answer, an interview coming up and a letter with one
                  sentence that may not be true. Change whatever you like. The copy is yours alone,
                  and it&apos;s gone after a day.
                </p>
              </div>
              <OpenDemo>Try the demo</OpenDemo>
              <p className="border-t border-line pt-6 text-sm text-fg-muted">
                Accounts are by invite for now. If you&apos;d like one, write to <Author />.
              </p>
            </div>
          </div>
        </section>
      </main>

      <footer className="mx-auto max-w-5xl px-5 text-sm text-fg-muted md:px-10">
        <div className="flex flex-wrap justify-between gap-x-8 gap-y-3 border-t border-line py-8">
          <p>
            Built by <Author />. The jobs come from the public feeds that employers publish.
          </p>
          <nav aria-label="More about Landswell" className="flex flex-wrap gap-x-6 gap-y-3">
            <a href={REPOSITORY} className={linkClasses}>
              Source code
            </a>
            <Link href="/privacy" className={linkClasses}>
              Privacy
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}
