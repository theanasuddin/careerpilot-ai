"use client";

import { LoaderCircle, Pencil } from "lucide-react";
import { useState } from "react";

import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { Field } from "@/components/ui/field";
import { TagInput } from "@/components/ui/tag-input";
import type { FullProfile } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useSaveSkills } from "@/lib/api/queries";
import { MAX_SKILLS } from "@/lib/profile";

type Skill = FullProfile["skills"][number];

export const SKILLS_HINT =
  "Press Enter after each one. Only list what you'd be happy to be asked about in an interview.";

function groupsOf(skills: Skill[]): [string, Skill[]][] {
  const groups = Object.groupBy(skills, (skill) => skill.group ?? "Other");
  return (Object.entries(groups) as [string, Skill[]][]).sort(
    ([a, first], [b, second]) => Number(a === "Other") - Number(b === "Other") || second.length - first.length,
  );
}

export function SkillsSection({ skills }: { skills: Skill[] }) {
  // Null while looking, a list while editing.
  const [draft, setDraft] = useState<string[] | null>(null);
  const save = useSaveSkills();
  useUnsavedWarning(draft !== null);
  const error = messageOf(save.error);

  function close() {
    setDraft(null);
    save.reset();
  }

  async function submit(names: string[]) {
    try {
      await save.mutateAsync(names);
      close();
    } catch {
      // The message comes from save.error.
    }
  }

  return (
    <Card id="skills" aria-labelledby="skills-title" className="scroll-mt-24">
      <CardHeader
        id="skills-title"
        title="Skills"
        alone={!skills.length && !draft}
        description={
          skills.length || draft ? undefined : "Tools, languages and methods you know. Every job is compared with this list."
        }
        action={
          draft ? null : (
            <Button variant="secondary" size="sm" onClick={() => setDraft(skills.map((skill) => skill.name))}>
              <Pencil aria-hidden="true" />
              {skills.length ? "Edit" : "Add skills"}
            </Button>
          )
        }
      />
      {draft ? (
        <div className="space-y-5">
          <Field id="skills-input" label="Your skills" hint={SKILLS_HINT} error={error}>
            <TagInput
              id="skills-input"
              value={draft}
              onChange={setDraft}
              placeholder="Python, PostgreSQL, Kubernetes"
              max={MAX_SKILLS}
              maxLength={60}
              itemLabel="skill"
              describedBy={error ? "skills-input-error" : "skills-input-hint"}
            />
          </Field>
          <div className="flex gap-2">
            <Button size="sm" disabled={save.isPending} onClick={() => void submit(draft)}>
              {save.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
              Save
            </Button>
            <Button variant="ghost" size="sm" disabled={save.isPending} onClick={close}>
              Cancel
            </Button>
          </div>
        </div>
      ) : skills.length ? (
        <dl className="space-y-4">
          {groupsOf(skills).map(([group, members]) => (
            <div key={group} className="grid gap-x-6 gap-y-1.5 sm:grid-cols-[11rem_minmax(0,1fr)]">
              <dt className="text-sm text-fg-muted">{group}</dt>
              <dd className="flex flex-wrap items-start gap-1.5">
                {members.map((skill) => (
                  <Chip key={skill.slug} className="text-fg">
                    {skill.name}
                  </Chip>
                ))}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
    </Card>
  );
}
