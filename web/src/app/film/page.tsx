import { readFileSync } from "node:fs";
import { join } from "node:path";

import type { Metadata } from "next";

import { Logo } from "@/components/brand/logo";
import { OpenDemo } from "@/components/demo/open-demo";
import { Film } from "@/components/film/film";
import { JsonLd } from "@/components/seo/json-ld";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { Glow } from "@/components/ui/glow";
import { filmLines } from "@/lib/film";
import { publicPage, SITE } from "@/lib/site";

const TITLE = "Landswell in 100 seconds";
const ABOUT_IT =
  "A film of a job search with Landswell: from the jobs it picks in the morning to the letter, the board and the offer.";

export const metadata: Metadata = publicPage("/film", TITLE, ABOUT_IT);

const THE_FILM = {
  "@type": "VideoObject",
  name: TITLE,
  description: ABOUT_IT,
  thumbnailUrl: `${SITE}/film/opengraph-image.jpg`,
  contentUrl: `${SITE}/film/landswell.mp4`,
  uploadDate: "2026-12-24T18:00:00+02:00",
  duration: "PT1M45S",
};

export default function FilmPage() {
  const lines = filmLines(readFileSync(join(process.cwd(), "public/film/landswell.vtt"), "utf8"));
  return (
    <div className="relative isolate min-h-dvh overflow-x-clip">
      <JsonLd data={THE_FILM} />
      <Glow />
      <header className="mx-auto flex max-w-5xl items-center justify-between px-5 py-6 md:px-10">
        <Logo />
        <ThemeMenu align="end" />
      </header>
      <main className="mx-auto max-w-5xl space-y-12 px-5 pb-24 pt-6 md:px-10">
        <div className="space-y-4">
          <h1 className="text-3xl font-bold tracking-tight md:text-4xl">{TITLE}</h1>
          <p className="max-w-prose leading-relaxed text-fg-muted">
            Follow Mira, a made-up backend developer in Tampere, through her job search. It&apos;s
            the live app you see. The open jobs are real, and the ones she has applied to are made
            up. The film has no sound.
          </p>
        </div>
        <Film lines={lines} />
        <section aria-labelledby="now-you" className="space-y-5 border-t border-line pt-10">
          <div className="max-w-prose space-y-2">
            <h2 id="now-you" className="text-xl font-semibold tracking-tight">
              Now have a look yourself
            </h2>
            <p className="leading-relaxed text-fg-muted">
              The demo gives you a copy of Mira&apos;s job search to change as you like. It&apos;s
              yours for a day, and you need no account.
            </p>
          </div>
          <OpenDemo>Try the demo</OpenDemo>
        </section>
      </main>
    </div>
  );
}
