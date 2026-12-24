import { ArrowRight, Check } from "lucide-react";
import Link from "next/link";

import { Card, CardHeader } from "@/components/ui/card";
import type { FullProfile, Preferences } from "@/lib/api/client";

type Step = {
  title: string;
  body: string;
  done: boolean;
  link: { href: string; label: string };
};

function stepsFor(profile: FullProfile, preferences: Preferences): Step[] {
  return [
    {
      title: "Upload your CV",
      body: "CareerPilot reads your jobs, studies and skills from it, and you check the result.",
      done: profile.items.length > 0 && profile.skills.length > 0,
      link: { href: "/documents", label: "Choose a file" },
    },
    {
      title: "Add your name and headline",
      body: "Cover letters and the agent use them to introduce you.",
      done: Boolean(profile.full_name && profile.headline),
      link: { href: "/profile", label: "Edit your profile" },
    },
    {
      title: "Say what you're looking for",
      body: "Job titles and places count in every score, and decide which jobs you see first.",
      done: preferences.job_titles.length > 0 && preferences.locations.length > 0,
      link: { href: "/settings#preferences", label: "Set preferences" },
    },
  ];
}

function Marker({ done }: { done: boolean }) {
  if (done) {
    return (
      <span className="grid size-6 place-items-center rounded-full bg-success/15 text-success ring-1 ring-success/40">
        <Check className="size-3.5" aria-hidden="true" />
      </span>
    );
  }
  return <span className="size-6 shrink-0 rounded-full bg-fill ring-2 ring-inset ring-hue/70" />;
}

/** Whether the scout has what it needs to pick jobs. A name can wait. */
export function canPick(profile: FullProfile, preferences: Preferences): boolean {
  const knowsThem = profile.items.length > 0 || profile.skills.length > 0;
  return knowsThem && preferences.job_titles.length > 0 && preferences.locations.length > 0;
}

/** What to do before the scores mean something. Gone once it's all done. */
export function SetupChecklist({ profile, preferences }: { profile: FullProfile; preferences: Preferences }) {
  const steps = stepsFor(profile, preferences);
  const done = steps.filter((step) => step.done).length;
  if (done === steps.length) return null;

  return (
    <Card aria-labelledby="setup-title">
      <CardHeader
        id="setup-title"
        title="Get set up"
        description={done ? `${done} of ${steps.length} done.` : "Takes about five minutes."}
      />
      <ol className="space-y-0">
        {steps.map((step, index) => (
          <li key={step.title} className="relative flex gap-4 pb-6 last:pb-0">
            {index < steps.length - 1 ? (
              <span className="absolute left-3 top-7 h-[calc(100%-1.75rem)] w-px bg-line" aria-hidden="true" />
            ) : null}
            <Marker done={step.done} />
            <div className="min-w-0 flex-1 space-y-1">
              <p className="text-sm font-medium text-fg">
                {step.title}
                {step.done ? <span className="sr-only"> (done)</span> : null}
              </p>
              <p className="text-sm text-fg-muted">{step.body}</p>
              {step.done ? null : (
                <Link
                  href={step.link.href}
                  className="group inline-flex items-center gap-1 pt-1 text-sm font-medium text-accent-text"
                >
                  {step.link.label}
                  <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
                </Link>
              )}
            </div>
          </li>
        ))}
      </ol>
    </Card>
  );
}
