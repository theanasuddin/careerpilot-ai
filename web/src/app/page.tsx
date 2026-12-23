import { Check, Minus } from "lucide-react";

import { Logo } from "@/components/brand/logo";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { ButtonLink } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Glow } from "@/components/ui/glow";
import { HairlineFrame } from "@/components/ui/hairline-frame";

const STEPS = [
  {
    title: "Tell it what you're after",
    body: "Upload your CV and choose the roles, cities and ways of working you want. CareerPilot reads your skills and experience from the CV, and you can fix anything it gets wrong.",
  },
  {
    title: "It reads the job boards all day",
    body: "It collects openings from the public job feeds that Finnish and European employers publish, and you can paste in any ad you find yourself. The same job posted twice shows up once.",
  },
  {
    title: "Each job gets a score, with the reasons",
    body: "A score out of 100 from your skills, experience, languages and location. Next to it you see the skills you have, the ones you're missing, and requirements such as fluent Finnish that rule a job out.",
  },
  {
    title: "It helps you apply and keeps track",
    body: "Draft a cover letter in your own voice, then check it for claims your CV doesn't back up. Every application sits on one board, from saved to offer, with reminders for deadlines.",
  },
];

function ExampleMatch() {
  return (
    <div className="relative mx-auto w-full max-w-sm">
      <HairlineFrame />
      <article className="rounded-xl bg-surface/70 p-5 shadow-sm ring-1 ring-line">
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-1">
            <p className="text-xs uppercase tracking-wide text-fg-muted">Example match</p>
            <h2 className="text-base font-semibold leading-snug">Data Engineer</h2>
            <p className="text-sm text-fg-muted">Nordlake Analytics, Tampere, hybrid</p>
          </div>
          <div className="text-right">
            <p className="text-3xl font-bold tabular-nums leading-none">82</p>
            <p className="mt-1 text-xs text-fg-muted">out of 100</p>
          </div>
        </div>
        <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-line" aria-hidden="true">
          <div className="h-full w-[82%] rounded-full bg-hue" />
        </div>
        <ul className="mt-5 space-y-2 text-sm">
          <li className="flex items-start gap-2">
            <Check className="mt-0.5 size-4 shrink-0 text-success" aria-label="Matches" />
            <span>Python, SQL, Airflow and dbt, all on your CV</span>
          </li>
          <li className="flex items-start gap-2">
            <Check className="mt-0.5 size-4 shrink-0 text-success" aria-label="Matches" />
            <span>English is enough, Finnish is a plus</span>
          </li>
          <li className="flex items-start gap-2">
            <Minus className="mt-0.5 size-4 shrink-0 text-fg-muted" aria-label="Missing" />
            <span className="text-fg-muted">Kafka is listed and isn&apos;t on your CV</span>
          </li>
        </ul>
        <ul className="mt-5 flex flex-wrap gap-1.5" aria-label="Job details">
          <li><Chip>Full-time</Chip></li>
          <li><Chip>Mid-level</Chip></li>
          <li><Chip>Apply by 15 Jan</Chip></li>
        </ul>
      </article>
    </div>
  );
}

export default function LandingPage() {
  return (
    <div className="relative isolate min-h-dvh">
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

      <main className="mx-auto max-w-5xl px-5 pb-24 md:px-10">
        <section className="grid items-center gap-16 py-14 md:grid-cols-[1.15fr_1fr] md:py-24">
          <div className="space-y-6">
            <p className="inline-flex w-fit items-center gap-2 rounded-full bg-surface px-3 py-1 text-xs text-fg ring-1 ring-inset ring-line">
              <span className="size-2 rounded-full bg-hue" aria-hidden="true" />
              Accounts by invite, the demo is open
            </p>
            <h1 className="text-4xl font-bold tracking-tight md:text-5xl">
              Find the jobs worth applying to
            </h1>
            <p className="max-w-prose text-base leading-relaxed text-fg-muted md:text-lg">
              CareerPilot checks employers&apos; job boards every four hours, scores each opening
              against your CV and tells you why it fits or doesn&apos;t. When one looks right, it
              helps you write the application.
            </p>
            <p className="max-w-prose text-sm text-fg-muted">
              Made for software, data and AI roles in Finland and the rest of Europe.
            </p>
            <div className="flex flex-wrap gap-3 pt-2">
              <ButtonLink href="/demo">Try the demo</ButtonLink>
              <ButtonLink href="#how-it-works" variant="secondary">
                How it works
              </ButtonLink>
            </div>
          </div>
          <ExampleMatch />
        </section>

        <section id="how-it-works" className="scroll-mt-8 py-10">
          <h2 className="text-3xl font-bold tracking-tight">How it works</h2>
          <ol className="mt-10 max-w-2xl">
            {STEPS.map((step, index) => (
              <li key={step.title} className="relative grid gap-1 pb-10 pl-10 last:pb-0">
                {index < STEPS.length - 1 ? (
                  <span
                    className="absolute left-[0.3125rem] top-3 h-full w-px bg-line"
                    aria-hidden="true"
                  />
                ) : null}
                <span
                  className="absolute left-0 top-1.5 size-3 rounded-full bg-hue ring-4 ring-fill"
                  aria-hidden="true"
                />
                <p className="font-mono text-xs text-fg-muted">Step {index + 1}</p>
                <h3 className="text-lg font-semibold">{step.title}</h3>
                <p className="text-sm leading-relaxed text-fg-muted">{step.body}</p>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="mx-auto max-w-5xl border-t border-line px-5 py-8 text-sm text-fg-muted md:px-10">
        Built by{" "}
        <a
          href="https://anas-uddin.vercel.app"
          className="text-fg underline decoration-dotted underline-offset-4 hover:text-accent-text"
        >
          Anas Uddin
        </a>
        . Job listings come from the public job feeds that employers publish.
      </footer>
    </div>
  );
}
