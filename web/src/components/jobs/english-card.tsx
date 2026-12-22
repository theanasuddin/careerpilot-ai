import { useId } from "react";

import { Card } from "@/components/ui/card";
import type { Job } from "@/lib/api/client";
import { languageName } from "@/lib/languages";

/** For an ad in another language: its title and gist in English, written by a model. */
export function EnglishCard({ job }: { job: Job }) {
  const id = useId();
  const { english, language } = job;
  if (!english) return null;
  // Many ads in Finnish already have a title in English.
  const newTitle = english.title.toLowerCase() !== job.title.toLowerCase();
  return (
    <Card aria-labelledby={id} className="space-y-3">
      <h2 id={id} className="text-lg font-semibold leading-tight text-fg">
        {newTitle ? `In English: ${english.title}` : "In English"}
      </h2>
      <p className="max-w-prose text-sm leading-relaxed text-fg">{english.summary}</p>
      <p className="text-xs text-fg-muted">
        Written by {english.made_by} from the ad{language ? ` in ${languageName(language)}` : ""}. It can be
        wrong, so check the ad itself.
      </p>
    </Card>
  );
}
