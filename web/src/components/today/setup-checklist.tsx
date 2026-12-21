import { ArrowRight, Check } from "lucide-react";
import Link from "next/link";

import { Card, CardHeader } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import type { Me } from "@/lib/api/client";
import { cn } from "@/lib/cn";

type Step = {
  title: string;
  body: string;
  done: boolean;
  link?: { href: string; label: string };
  soon?: boolean;
};

function stepsFor(me: Me): Step[] {
  const { profile, preferences } = me;
  return [
    {
      title: "Add your name and headline",
      body: "Cover letters and the agent use them to describe you.",
      done: Boolean(profile.full_name && profile.headline),
      link: { href: "/settings#profile", label: "Edit profile" },
    },
    {
      title: "Say what you're looking for",
      body: "Job titles and places decide which openings reach you.",
      done: preferences.job_titles.length > 0 && preferences.locations.length > 0,
      link: { href: "/settings#preferences", label: "Set preferences" },
    },
    {
      title: "Upload your CV",
      body: "CareerPilot will read your skills and experience from it.",
      done: false,
      soon: true,
    },
    {
      title: "Get your first matches",
      body: "Job feeds and scoring switch on after CV upload.",
      done: false,
      soon: true,
    },
  ];
}

function Marker({ step }: { step: Step }) {
  if (step.done) {
    return (
      <span className="grid size-6 place-items-center rounded-full bg-success/15 text-success ring-1 ring-success/40">
        <Check className="size-3.5" aria-hidden="true" />
      </span>
    );
  }
  return (
    <span
      className={cn(
        "size-6 shrink-0 rounded-full bg-fill",
        step.soon ? "border border-dashed border-field" : "ring-2 ring-inset ring-hue/70",
      )}
    />
  );
}

export function SetupChecklist({ me }: { me: Me }) {
  const steps = stepsFor(me);
  const actionable = steps.filter((step) => !step.soon);
  const done = actionable.filter((step) => step.done).length;
  const allDone = done === actionable.length;

  return (
    <Card aria-labelledby="setup-title">
      <CardHeader
        id="setup-title"
        title={allDone ? "You're set up for now" : "Get set up"}
        description={
          allDone
            ? "The next steps arrive with CV upload."
            : `${done} of ${actionable.length} done. Takes about two minutes.`
        }
      />
      <ol className="space-y-0">
        {steps.map((step, index) => (
          <li key={step.title} className="relative flex gap-4 pb-6 last:pb-0">
            {index < steps.length - 1 ? (
              <span className="absolute left-3 top-7 h-[calc(100%-1.75rem)] w-px bg-line" aria-hidden="true" />
            ) : null}
            <Marker step={step} />
            <div className="min-w-0 flex-1 space-y-1">
              <p className={cn("flex flex-wrap items-center gap-2 text-sm font-medium", step.soon ? "text-fg-muted" : "text-fg")}>
                {step.title}
                {step.done ? <span className="sr-only">(done)</span> : null}
                {step.soon ? <Chip>Soon</Chip> : null}
              </p>
              <p className="text-sm text-fg-muted">{step.body}</p>
              {step.link && !step.done ? (
                <Link
                  href={step.link.href}
                  className="group inline-flex items-center gap-1 pt-1 text-sm font-medium text-accent-text"
                >
                  {step.link.label}
                  <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
                </Link>
              ) : null}
            </div>
          </li>
        ))}
      </ol>
    </Card>
  );
}
