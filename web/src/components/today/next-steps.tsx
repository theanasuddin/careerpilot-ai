"use client";

import { EyeOff } from "lucide-react";

import { FollowUp } from "@/components/applications/follow-up";
import { Button, ButtonLink } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import { useApplications, useNotNow, useNudges } from "@/lib/api/applications";
import type { Nudge } from "@/lib/api/client";
import { useMe, useSavePreferences } from "@/lib/api/queries";

import { useComingUp } from "./coming-up";
import { Section } from "./section";

/** Where to go with those that lead to an application. */
const LINKS: Partial<Record<Nudge["kind"], { label: string; at?: string }>> = {
  plan: { label: "Plan it", at: "#next-step" },
  send_it: { label: "Send it" },
  finish: { label: "Go on with it" },
  decide: { label: "Have a look" },
  follow_up: { label: "Follow up", at: "#next-step" },
  look_back: { label: "Write it down", at: "/interview" },
};

function SkipEmployer({ name }: { name: string }) {
  const { data: me } = useMe();
  const save = useSavePreferences();
  if (!me) return null;
  const { preferences } = me;
  return (
    <>
      <Button
        size="sm"
        variant="secondary"
        disabled={save.isPending}
        onClick={() =>
          save.mutate({ ...preferences, excluded_companies: [...preferences.excluded_companies, name] })
        }
      >
        <EyeOff aria-hidden="true" />
        Skip its jobs
      </Button>
      <Problem error={save.error} />
    </>
  );
}

function Action({ nudge: { kind, application_id: id, employer } }: { nudge: Nudge }) {
  const { data } = useApplications();
  if (kind === "skip_employer") return employer ? <SkipEmployer name={employer} /> : null;
  const application = data?.items.find((item) => item.id === id);
  if (kind === "follow_up" && application) return <FollowUp application={application} />;
  const link = LINKS[kind];
  return id && link ? (
    <ButtonLink size="sm" variant="secondary" href={`/applications/${id}${link.at ?? ""}`}>
      {link.label}
    </ButtonLink>
  ) : null;
}

/** What slips on the board, with something to do about each. What someone has planned
 * themselves is under "Coming up". */
export function NextSteps() {
  const { data: nudges } = useNudges();
  const notNow = useNotNow();
  // The list above this one has a link to the board already.
  const hasLink = useComingUp().length > 0;
  if (!nudges?.length) return null;
  return (
    <Section
      id="next-steps"
      title="Next steps"
      link={hasLink ? undefined : { href: "/applications", label: "Go to your board" }}
    >
      <ul className="divide-y divide-line rounded-xl bg-surface/50 px-4 ring-1 ring-line md:px-5">
        {nudges.map((nudge) => (
          <li
            key={nudge.key}
            className="flex flex-col gap-x-6 gap-y-3 py-3.5 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="min-w-0 space-y-0.5 [overflow-wrap:anywhere]">
              <h3 className="text-sm font-medium text-fg">{nudge.title}</h3>
              <p className="text-xs leading-relaxed text-fg-muted">{nudge.text}</p>
            </div>
            <div className="flex shrink-0 flex-wrap items-center gap-1">
              <Action nudge={nudge} />
              <Button
                size="sm"
                variant="ghost"
                onClick={() => notNow.mutate(nudge.key)}
                aria-label={`Not now: ${nudge.title}`}
              >
                Not now
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </Section>
  );
}
