"use client";

import { X } from "lucide-react";
import { useState } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useClientValue } from "@/components/ui/use-client-value";
import { useRatings } from "@/lib/api/queries";

const HIDDEN_KEY = "cp:rate-prompt-hidden";

const wasHidden = () => localStorage.getItem(HIDDEN_KEY) !== null;

/** Asks for the ratings that the scores are measured with, until they're in or someone has
 * had enough of it. Settings has the same link. */
export function RatePrompt() {
  const { data } = useRatings();
  const hidden = useClientValue(wasHidden, true);
  const [closed, setClosed] = useState(false);
  if (!data || hidden || closed) return null;
  const rated = data.jobs.filter((job) => job.rating).length;
  if (data.jobs.length && rated === data.jobs.length) return null;

  return (
    <Card aria-labelledby="rate-prompt" className="relative flex flex-col gap-4 sm:flex-row sm:items-center sm:gap-8">
      <div className="flex-1 space-y-1 pr-8 sm:pr-0">
        <h2 id="rate-prompt" className="text-lg font-semibold leading-tight text-fg">
          Do the scores get it right?
        </h2>
        <p className="text-sm text-fg-muted">
          {rated
            ? `You've rated ${rated} of ${data.jobs.length} jobs. The numbers come when you're done.`
            : "Rate 40 jobs without seeing their scores, and find out how often CareerPilot agrees with you. It takes about 15 minutes."}
        </p>
      </div>
      <div className="flex items-center gap-2">
        <ButtonLink href="/jobs/rate" variant="secondary">
          {rated ? "Go on" : "Rate jobs"}
        </ButtonLink>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Hide this"
          title="Hide this"
          className="max-sm:absolute max-sm:right-3 max-sm:top-3"
          onClick={() => {
            localStorage.setItem(HIDDEN_KEY, "yes");
            setClosed(true);
          }}
        >
          <X aria-hidden="true" />
        </Button>
      </div>
    </Card>
  );
}
