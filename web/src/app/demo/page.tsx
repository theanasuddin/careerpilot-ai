import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Logo } from "@/components/brand/logo";
import { OpenDemo } from "@/components/demo/open-demo";
import { OverNote } from "@/components/demo/over-note";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { Glow } from "@/components/ui/glow";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import { publicPage } from "@/lib/site";

export const metadata: Metadata = publicPage(
  "/demo",
  "Try the demo: a job search over real openings | Landswell",
  "Look around Landswell as Mira Lind, a made-up backend developer in Tampere. The open jobs are real, and you don't need an account.",
);

const FACTS = [
  {
    term: "Real",
    text: "The open jobs. Landswell reads them from employers' own job boards every four hours and scores each one against Mira's CV.",
  },
  {
    term: "Made up",
    text: "Mira, and the employers she has applied to. Their ads say so.",
  },
  {
    term: "Yours",
    text: "Whatever you change. You get your own copy, and it's gone after a day.",
  },
];

export default function DemoPage() {
  return (
    <main className="relative isolate flex min-h-dvh flex-col items-center justify-center overflow-x-clip px-5 py-20">
      <Glow />
      <div className="absolute right-5 top-5">
        <ThemeMenu align="end" />
      </div>
      <div className="w-full max-w-lg">
        <Logo className="mb-10" />
        <Suspense>
          <OverNote />
        </Suspense>
        <div className="relative">
          <HairlineFrame />
          <div className="space-y-6 rounded-xl bg-surface/60 p-6 shadow-sm ring-1 ring-line md:p-8">
            <div className="space-y-3">
              <h1 className="text-2xl font-bold tracking-tight">Look around as Mira</h1>
              <p className="text-sm leading-relaxed text-fg-muted">
                Landswell finds jobs that fit your CV, says why they do, and helps you write the
                application. Mira Lind is a backend developer in Tampere who&apos;s looking for a team
                that works in English. Borrow her job search and see how it goes.
              </p>
            </div>
            <dl className="space-y-3 border-t border-line pt-6 text-sm">
              {FACTS.map(({ term, text }) => (
                <div key={term} className="grid gap-x-4 sm:grid-cols-[5rem_1fr]">
                  <dt className="font-medium text-fg">{term}</dt>
                  <dd className="leading-relaxed text-fg-muted">{text}</dd>
                </div>
              ))}
            </dl>
            <OpenDemo>Open the demo</OpenDemo>
            <p className="text-xs text-fg-muted">No sign-up, and no email address.</p>
          </div>
        </div>
        <p className="mt-10 text-center text-sm text-fg-muted">
          <Link href="/" className="underline decoration-dotted underline-offset-4 hover:text-fg">
            What is Landswell?
          </Link>
          <span className="mx-3" aria-hidden="true">
            ·
          </span>
          <Link href="/privacy" className="underline decoration-dotted underline-offset-4 hover:text-fg">
            Privacy
          </Link>
        </p>
      </div>
    </main>
  );
}
