"use client";

import { FileUp } from "lucide-react";
import { useRef, useState, type Ref } from "react";

import { ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import type { FullProfile, Notice } from "@/lib/api/client";
import { useNotices } from "@/lib/api/noticed";
import { useProfile, useProfileReplacements, useSaveItems } from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { goTo } from "@/lib/go-to";
import { KIND_ORDER, type EditableItem, type ItemKind } from "@/lib/profile";

import { AboutForm } from "./about-form";
import { AddSections } from "./add-sections";
import type { ItemField } from "./item-form";
import { ItemsSection, type ItemsHandle } from "./items-section";
import { LanguagesSection, type LanguagesHandle } from "./languages-section";
import { NoticedCard } from "./noticed-card";
import { SkillsSection } from "./skills-section";

// These stand on the page even when they're empty. The others wait until they're needed.
const ALWAYS_SHOWN: ItemKind[] = ["experience", "education", "project"];

/** On a large screen there's room for the list of what to look at beside all this. */
const BESIDE = "xl:grid xl:grid-cols-[minmax(0,1fr)_20rem] xl:items-start xl:gap-x-12 xl:space-y-0";

function SavedItems({
  kind,
  profile,
  justAdded,
  ref,
}: {
  kind: ItemKind;
  profile: FullProfile;
  justAdded: boolean;
  ref: Ref<ItemsHandle>;
}) {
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
      ref={ref}
      id={kind}
      kind={kind}
      items={profile.items.filter((item) => item.kind === kind)}
      onSave={store}
      startWithNew={justAdded}
    />
  );
}

function Sections({ profile }: { profile: FullProfile }) {
  const [added, setAdded] = useState<ItemKind[]>([]);
  const lists = useRef(new Map<string, ItemsHandle>());
  const languages = useRef<LanguagesHandle>(null);
  const shown = KIND_ORDER.filter(
    (kind) =>
      ALWAYS_SHOWN.includes(kind) || added.includes(kind) || profile.items.some((item) => item.kind === kind),
  );
  const isEmpty = !profile.items.length && !profile.skills.length;

  /** To a place that the check of the CV names, such as "about-phone" or "experience-2-points", and
   * to the word there that it's about. */
  function show({ where, word }: Notice) {
    const [section, which = "", field] = where.split("-");
    const place = document.getElementById(where);
    if (field) lists.current.get(section)?.open(Number(which), field as ItemField, word);
    else if (section === "languages") languages.current?.add(which);
    else if (which) goTo(place, { word });
    else goTo(place?.querySelector("button"), { section: place });
  }

  return (
    <div data-wide={isEmpty ? undefined : true} className={cn("space-y-6", !isEmpty && BESIDE)}>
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
      ) : (
        <div className="xl:col-start-2 xl:row-start-1 xl:self-stretch">
          <div className="xl:sticky xl:top-8">
            <NoticedCard onGo={show} />
          </div>
        </div>
      )}
      <div className="min-w-0 space-y-6 xl:col-start-1 xl:row-start-1">
        <AboutForm profile={profile} />
        <SkillsSection skills={profile.skills} />
        {shown.map((kind) => (
          <SavedItems
            key={kind}
            ref={(list) => {
              if (list) lists.current.set(kind, list);
              else lists.current.delete(kind);
            }}
            kind={kind}
            profile={profile}
            justAdded={added.includes(kind)}
          />
        ))}
        <LanguagesSection ref={languages} languages={profile.languages} />
        <AddSections
          kinds={KIND_ORDER.filter((kind) => !shown.includes(kind))}
          onAdd={(kind) => setAdded((kinds) => [...kinds, kind])}
        />
      </div>
    </div>
  );
}

export function ProfileView() {
  const { data: profile, isPending, error, refetch } = useProfile();
  const replacements = useProfileReplacements();
  // Asked for at the same time, so that both are there at once.
  const noticed = useNotices();
  useScrollToHash(profile !== undefined && !noticed.isPending);

  return (
    <>
      <PageHeader
        title="Profile"
        description="What CareerPilot knows about you. Jobs are compared with it, and letters only claim what's here."
      />
      {isPending ? (
        <div data-wide className={cn("space-y-6", BESIDE)}>
          <Skeleton className="h-80 rounded-xl xl:order-2" />
          <div className="space-y-6">
            <Skeleton className="h-96 rounded-xl" />
            <Skeleton className="h-40 rounded-xl" />
          </div>
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <Sections key={replacements} profile={profile} />
      )}
    </>
  );
}
