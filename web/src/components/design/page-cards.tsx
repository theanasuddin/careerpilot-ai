"use client";

import type { ReactNode } from "react";

import { Card, CardHeader } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { Switch } from "@/components/ui/switch";
import type { Design, DesignPage } from "@/lib/api/client";
import { FILE_NAMES, inPages, LANGUAGES, PAGE_COUNTS, PAPERS, skillCounts } from "@/lib/design";

import { ChoiceRow } from "./choice-row";
import { LettersCard } from "./letters-card";
import { PartsList } from "./parts-list";
import type { KeepOff } from "./pieces-list";
import type { Set } from "./type-cards";

/** What's about someone's CV, letters and paper, whatever the style. */
export function PageCards({
  page,
  design,
  set,
  keepOff,
  tooLong,
  couldGo,
}: {
  page: DesignPage;
  design: Design;
  set: Set;
  keepOff: KeepOff;
  /** When it takes more pages than they want: what they could do. */
  tooLong: string | null;
  /** What they could take off so that it fits. */
  couldGo: ReactNode;
}) {
  const counts = skillCounts(page.skills);
  return (
    <>
      {/* On phones the preview covers the upper half. */}
      <Card id="cv" aria-labelledby="cv-title" className="scroll-mt-24 max-lg:scroll-mt-[calc(40dvh+9.5rem)]">
        <CardHeader id="cv-title" title="Your CV" />
        <div className="space-y-5">
          <div className="space-y-3">
            <ChoiceRow
              name="pages"
              label="How many pages"
              hint={
                tooLong !== null && design.pages ? (
                  <CheckNote>
                    It&apos;s too long for {inPages(design.pages)}, even in the smallest type that&apos;s easy to
                    read. {tooLong}
                  </CheckNote>
                ) : (
                  "Pick a limit, and smaller type and less space make it fit."
                )
              }
              options={PAGE_COUNTS}
              value={design.pages ? `${design.pages}` : "any"}
              onChange={(value) => set("pages", value === "any" ? null : Number(value))}
            />
            {couldGo}
          </div>
          {counts.length > 1 ? (
            <ChoiceRow
              name="most_skills"
              label="How many skills"
              hint={`You have ${page.skills}.${page.skills > 30 ? " We suggest 30 at most." : ""} The ones a job asks for stay first, then the ones your work shows most.`}
              options={counts}
              value={counts.find(({ value }) => value === `${design.most_skills}`)?.value ?? "all"}
              onChange={(value) => set("most_skills", value === "all" ? null : Number(value))}
            />
          ) : null}
          <Switch
            label="Sort the skills by kind"
            hint="A line for programming, one for databases and so on, with your languages below. Otherwise they're all in one list."
            checked={design.skills_by_kind}
            onChange={(event) => set("skills_by_kind", event.target.checked)}
          />
          <ChoiceRow
            name="language"
            label="Headings in"
            hint="The language of your profile, unless you pick another. Dates and the names of languages go with it."
            options={LANGUAGES}
            value={design.language ?? page.language}
            onChange={(value) => set("language", value === page.language ? null : value)}
          />
          <PartsList key={design.language ?? page.language} page={page} design={design} set={set} keepOff={keepOff} />
        </div>
      </Card>
      <LettersCard page={page} design={design} set={set} />
      <Card aria-labelledby="files-title">
        <CardHeader id="files-title" title="Paper and files" />
        <div className="space-y-5">
          <ChoiceRow
            name="paper"
            label="Paper"
            hint="A4 everywhere but in North America."
            options={PAPERS}
            value={design.paper}
            onChange={(value) => set("paper", value)}
          />
          <ChoiceRow
            name="file_names"
            label="File names"
            hint={
              <>
                After your name and what it is. Your CV for a job is called{" "}
                <span className="font-mono text-fg">{page.file_names[design.file_names]}</span>, for example.
              </>
            }
            options={FILE_NAMES}
            value={design.file_names}
            onChange={(value) => set("file_names", value)}
          />
        </div>
      </Card>
    </>
  );
}
