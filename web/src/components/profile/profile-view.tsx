"use client";

import { FileUp } from "lucide-react";
import { useState } from "react";

import { ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import type { FullProfile } from "@/lib/api/client";
import { useProfile, useProfileReplacements, useSaveItems } from "@/lib/api/queries";
import { KIND_ORDER, type EditableItem, type ItemKind } from "@/lib/profile";

import { AboutForm } from "./about-form";
import { AddSections } from "./add-sections";
import { ItemsSection } from "./items-section";
import { LanguagesSection } from "./languages-section";
import { SkillsSection } from "./skills-section";

// These stand on the page even when they're empty. The others wait until they're needed.
const ALWAYS_SHOWN: ItemKind[] = ["experience", "education", "project"];

function SavedItems({ kind, profile, justAdded }: { kind: ItemKind; profile: FullProfile; justAdded: boolean }) {
  const save = useSaveItems(kind);

  async function store(items: EditableItem[]) {
    await save.mutateAsync(
      items.map(({ title, organization, location, start_date, end_date, is_current, url, highlights }) => ({
        title,
        organization,
        location,
        start_date,
        end_date,
        is_current,
        url,
        highlights,
      })),
    );
  }

  return (
    <ItemsSection
      kind={kind}
      items={profile.items.filter((item) => item.kind === kind)}
      onSave={store}
      startWithNew={justAdded}
    />
  );
}

function Sections({ profile }: { profile: FullProfile }) {
  const [added, setAdded] = useState<ItemKind[]>([]);
  const shown = KIND_ORDER.filter(
    (kind) =>
      ALWAYS_SHOWN.includes(kind) || added.includes(kind) || profile.items.some((item) => item.kind === kind),
  );
  const isEmpty = !profile.items.length && !profile.skills.length;

  return (
    <div className="space-y-6">
      {isEmpty ? (
        <Card className="flex flex-wrap items-center justify-between gap-4">
          <div className="max-w-prose space-y-1">
            <h2 className="font-semibold text-fg">Start with your CV</h2>
            <p className="text-sm leading-relaxed text-fg-muted">
              Upload it and CareerPilot fills in most of this page. You check it before anything is
              saved.
            </p>
          </div>
          <ButtonLink href="/documents">
            <FileUp aria-hidden="true" />
            Upload your CV
          </ButtonLink>
        </Card>
      ) : null}
      <AboutForm profile={profile} />
      <SkillsSection skills={profile.skills} />
      {shown.map((kind) => (
        <SavedItems key={kind} kind={kind} profile={profile} justAdded={added.includes(kind)} />
      ))}
      <LanguagesSection languages={profile.languages} />
      <AddSections
        kinds={KIND_ORDER.filter((kind) => !shown.includes(kind))}
        onAdd={(kind) => setAdded((kinds) => [...kinds, kind])}
      />
    </div>
  );
}

export function ProfileView() {
  const { data: profile, isPending, error, refetch } = useProfile();
  const replacements = useProfileReplacements();
  useScrollToHash(profile !== undefined);

  return (
    <>
      <PageHeader
        title="Profile"
        description="What CareerPilot knows about you. Jobs are compared with it, and letters only claim what's here."
      />
      {isPending ? (
        <div className="space-y-6">
          <Skeleton className="h-96 rounded-xl" />
          <Skeleton className="h-40 rounded-xl" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <Sections key={replacements} profile={profile} />
      )}
    </>
  );
}
