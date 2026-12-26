"use client";

import { FileUp } from "lucide-react";
import { useMemo, useRef, useState, type Ref } from "react";
import { flushSync } from "react-dom";

import { ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import type { FullProfile, Notice } from "@/lib/api/client";
import { useNotices } from "@/lib/api/noticed";
import {
  useKeepOffCv,
  useProfile,
  useProfileReplacements,
  useSaveItems,
  useSaveOwnSections,
} from "@/lib/api/queries";
import { cn } from "@/lib/cn";
import { goTo } from "@/lib/go-to";
import { toOwnItem, toOwnSection } from "@/lib/own-sections";
import { LIST_ORDER, type EditableItem, type ItemKind, type ListKind } from "@/lib/profile";

import { AboutForm } from "./about-form";
import { AddSections } from "./add-sections";
import type { ItemField } from "./item-form";
import { ItemsSection, type ItemsHandle } from "./items-section";
import { LanguagesSection, type LanguagesHandle } from "./languages-section";
import { NoticedCard } from "./noticed-card";
import { SkillsSection } from "./skills-section";
import { StoriesCard } from "./stories-card";

// These stand on the page even when they're empty. The others wait until they're needed.
const ALWAYS_SHOWN: ListKind[] = ["experience", "education", "project"];

/** On a large screen there's room for the list of what to look at beside all this. */
const BESIDE = "xl:grid xl:grid-cols-[minmax(0,1fr)_20rem] xl:items-start xl:gap-x-12 xl:space-y-0";

/** Keeps an entry off their CV, or puts it on it again. */
function useKeepOff() {
  const keep = useKeepOffCv();
  return async ({ key }: EditableItem, off: boolean) => {
    if (key) await keep.mutateAsync({ keys: [key], off });
  };
}

function SavedItems({ kind, profile, ref }: { kind: ItemKind; profile: FullProfile; ref: Ref<ItemsHandle> }) {
  const save = useSaveItems(kind);
  const keepOff = useKeepOff();

  async function store(items: EditableItem[]) {
    await save.mutateAsync(
      items.map(({ title, organization, location, start_date, end_date, is_current, url, highlights, on_cv }) => ({
        title,
        organization,
        location,
        start_date,
        end_date,
        is_current,
        url,
        highlights,
        on_cv,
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
      onKeepOff={keepOff}
    />
  );
}

function SavedOwnSections({ profile, ref }: { profile: FullProfile; ref: Ref<ItemsHandle> }) {
  const save = useSaveOwnSections();
  const keepOff = useKeepOff();
  // An open form keeps what's typed as long as these stay the same.
  const items = useMemo(() => profile.own_sections.map(toOwnItem), [profile.own_sections]);

  async function store(next: EditableItem[]) {
    await save.mutateAsync(next.map(toOwnSection));
  }

  return <ItemsSection ref={ref} id="own" kind="own" items={items} onSave={store} onKeepOff={keepOff} />;
}

function Sections({ profile }: { profile: FullProfile }) {
  const filled = LIST_ORDER.filter((kind) =>
    kind === "own" ? profile.own_sections.length > 0 : profile.items.some((item) => item.kind === kind),
  );
  // A list that loses its last entry stays, so that it can be put back.
  const [opened, setOpened] = useState([...ALWAYS_SHOWN, ...filled]);
  const shown = LIST_ORDER.filter((kind) => opened.includes(kind) || filled.includes(kind));
  const lists = useRef(new Map<string, ItemsHandle>());
  const languages = useRef<LanguagesHandle>(null);
  const isEmpty = !profile.items.length && !profile.skills.length;

  /** Keeps what a list can do, for what's elsewhere on the page. */
  function keep(kind: ListKind, list: ItemsHandle | null) {
    if (list) lists.current.set(kind, list);
    else lists.current.delete(kind);
  }

  function add(kind: ListKind, heading?: string) {
    flushSync(() => setOpened((kinds) => [...kinds, kind]));
    lists.current.get(kind)?.add(heading);
  }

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
              Upload it and Landswell fills in most of this page. You check it before anything is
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
        {shown.map((kind) =>
          kind === "own" ? null : (
            <SavedItems key={kind} ref={(list) => keep(kind, list)} kind={kind} profile={profile} />
          ),
        )}
        <LanguagesSection ref={languages} languages={profile.languages} />
        {shown.includes("own") ? <SavedOwnSections ref={(list) => keep("own", list)} profile={profile} /> : null}
        <AddSections shown={shown} own={profile.own_sections.map(({ heading }) => heading)} onAdd={add} />
        <StoriesCard stories={profile.stories} />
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
        description="What Landswell knows about you. Jobs are compared with it, and letters only claim what's here."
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
