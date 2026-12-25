"use client";

import { ArrowLeft, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { Button } from "@/components/ui/button";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Problem } from "@/components/ui/problem";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import { useSettled } from "@/components/ui/use-settled";
import type { Design, DesignChoices, DesignPage } from "@/lib/api/client";
import { useDesign, useDesignPreview, useSaveDesign, useShorter } from "@/lib/api/design";
import { useKeepOffCv } from "@/lib/api/queries";
import {
  choose,
  couldGo,
  designHref,
  designOf,
  notesOn,
  SHOWN,
  standingOf,
  withoutThem,
  type Shown,
} from "@/lib/design";
import { goTo } from "@/lib/go-to";

import { CouldGo } from "./could-go";
import { PageCards } from "./page-cards";
import { PageRoom, Pages, PreviewStatus, TakeAlong } from "./preview";
import { StylePicker } from "./style-picker";
import { Suggestion } from "./suggestion";
import { TypeCards } from "./type-cards";

/** What only one of the two has. The preview turns to that one when it changes. */
const ONLY_IN: Partial<Record<keyof Design, Shown>> = {
  pages: "cv",
  most_skills: "cv",
  skills_by_kind: "cv",
  order: "cv",
  called: "cv",
  language: "cv",
  signature: "letter",
};
/** As many as the guides for Finland say. */
const MOST_ADVISED = 2;

/** What someone's documents look like. Every choice counts at once, and the preview shows it. */
export function DesignView() {
  const { data, error, refetch } = useDesign();
  // The page of an application leads here with its own documents.
  const application = useSearchParams().get("for");
  useScrollToHash(data !== undefined);

  return (
    <div data-wide className="space-y-6">
      <Link
        href={application ? `/applications/${application}` : "/documents"}
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        {application ? "Back to the application" : "Back to your documents"}
      </Link>
      {data ? (
        <Designer page={data} application={application} />
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <div className="space-y-6">
          <Skeleton className="h-9 w-80 max-w-full" />
          <div className="grid gap-8 lg:grid-cols-2">
            <Skeleton className="h-96 rounded-xl" />
            <Skeleton className="aspect-[210/297] rounded-sm" />
          </div>
        </div>
      )}
    </div>
  );
}

function Designer({ page, application }: { page: DesignPage; application: string | null }) {
  const [choices, setChoices] = useState(page.choices);
  const save = useSaveDesign();
  const keep = useKeepOffCv();
  const [saved, flashSaved] = useSavedFlash();
  const show: Shown = useSearchParams().get("show") === "letter" ? "letter" : "cv";
  const settled = useSettled(choices);
  // What a file is called changes nothing on its pages.
  const wanted = { choices: { ...settled, file_names: undefined }, show, application };
  const { data, error, isFetching, refetch } = useDesignPreview(wanted, page.signature);

  const design = designOf(page.styles, choices);
  const working = settled !== choices || keep.isPending || isFetching;
  // What there's to say about the last one isn't true of the next one.
  const done = working ? undefined : data;

  // What they've taken off with one press, as long as it's off.
  const [taken, setTaken] = useState<string[]>([]);
  useOnLeave(() => setTaken([]));
  const gone = page.pieces.filter(({ key }) => taken.includes(key));
  const isTooLong = show === "cv" && done?.fits === false;
  // Once something is gone, small type will do.
  const isCrowded = show === "cv" && done?.crowded === true && (isTooLong || !gone.length);
  const shorter = useShorter(settled, isCrowded);

  function change(next: DesignChoices) {
    setChoices(next);
    save.mutate(next, { onSuccess: flashSaved });
  }

  function turnTo(next: Shown) {
    if (next !== show) window.history.replaceState(null, "", designHref(application, next));
  }

  function set<Key extends keyof Design>(key: Key, value: Design[Key]) {
    change(choose(page.styles, choices, key, value));
    const only = ONLY_IN[key];
    if (only) turnTo(only);
  }

  function keepOff(keys: string[], off: boolean) {
    keep.mutateAsync({ keys, off }).then(flashSaved, () => setTaken([]));
    if (!off) setTaken(taken.filter((key) => !keys.includes(key)));
    turnTo("cv");
  }

  function goToSections() {
    const section = document.getElementById("sections");
    goTo(section?.querySelector<HTMLElement>("[aria-expanded]"), { section });
  }

  const pagesChosen = () => document.querySelector<HTMLElement>("[name=pages]:checked");

  function seeWhatCouldGo() {
    set("pages", MOST_ADVISED);
    requestAnimationFrame(() => goTo(pagesChosen(), { section: document.getElementById("cv") }));
  }

  function howItCouldFit() {
    if (isCrowded && !shorter.error) {
      return shorter.data?.spare.length === 0
        ? "Fewer points under your older jobs would help, or one more page."
        : "";
    }
    return "Take something off it, under Sections below.";
  }

  function whatCouldGo() {
    if (isCrowded && shorter.isPending) {
      return (
        <p className="flex items-center gap-2 text-xs text-fg-muted">
          <LoaderCircle className="size-3.5 shrink-0 animate-spin" aria-hidden="true" />
          Looking for what could go
        </p>
      );
    }
    if (isCrowded && shorter.data?.spare.length) {
      const keys = shorter.data.spare.map(({ key }) => key);
      return (
        <CouldGo
          says={withoutThem(shorter.data, !isTooLong)}
          groups={couldGo(shorter.data, page.pieces)}
          onPress={() => {
            keepOff(keys, true);
            setTaken([...taken, ...keys]);
          }}
          onChoose={goToSections}
        />
      );
    }
    if (gone.length) {
      return (
        <CouldGo
          says="Off your CV now, and still on your profile:"
          groups={[{ why: "", names: gone.map(({ name }) => name) }]}
          isOff
          onPress={() => {
            keepOff(taken, false);
            // The button goes with it.
            pagesChosen()?.focus();
          }}
        />
      );
    }
    return null;
  }

  return (
    <>
      <PageHeader
        title="Design of your documents"
        description="Your CV and your letters share one design. LaTeX sets the PDFs, and Word files follow it as closely as Word can."
      />
      {/* On phones the preview stays in sight while they choose. It couldn't in a grid. */}
      <div className="max-lg:space-y-6 lg:grid lg:grid-cols-2 lg:grid-rows-[auto_1fr] lg:gap-x-10 lg:gap-y-6">
        <StylePicker page={page} choices={choices} onChange={change} />
        <div className="max-lg:contents lg:col-start-2 lg:row-span-2 lg:row-start-1">
          <div className="max-lg:contents lg:sticky lg:top-8 lg:space-y-6">
            <div className="space-y-3 max-lg:sticky max-lg:top-14 max-lg:z-20 max-lg:-mx-5 max-lg:mt-6 max-lg:border-b max-lg:border-line max-lg:bg-fill max-lg:px-5 max-lg:py-3 md:max-lg:-mx-10 md:max-lg:px-10 lg:space-y-7">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-4">
                  <Segmented name="show" label="What to look at" options={SHOWN} value={show} onChange={turnTo} />
                  <PreviewStatus working={working} saved={saved}>
                    {data ? standingOf(data) : null}
                  </PreviewStatus>
                </div>
                <Problem error={save.error ?? keep.error} />
              </div>
              <PageRoom paper={design.paper}>
                {data ? (
                  <Pages preview={data} show={show} working={working} />
                ) : error ? (
                  <div className="space-y-3 rounded-lg border border-dashed border-field p-6">
                    <Problem error={error} />
                    <Button size="sm" variant="secondary" onClick={() => void refetch()}>
                      Try again
                    </Button>
                  </div>
                ) : (
                  <Skeleton className="aspect-(--ratio) w-full rounded-sm max-lg:max-h-[40dvh]" />
                )}
              </PageRoom>
            </div>
            {data ? (
              <div className="space-y-3 text-sm leading-relaxed text-fg-muted max-lg:my-6">
                <TakeAlong preview={data} wanted={wanted} />
                {done?.advice ? (
                  <Suggestion
                    advice={done.advice}
                    // The page with the CV for a job says what that one can do without.
                    toDo={application ? "Choose what stays" : "See what could go"}
                    onTake={(pages) => set("pages", pages)}
                    onFewer={application ? goToSections : seeWhatCouldGo}
                  />
                ) : null}
                {done ? notesOn(page, design, done, show).map((note) => <p key={note}>{note}</p>) : null}
              </div>
            ) : null}
          </div>
        </div>
        <div className="space-y-6">
          <TypeCards page={page} design={design} set={set} />
          <PageCards
            page={page}
            design={design}
            set={set}
            keepOff={({ key }, off) => keepOff([key], off)}
            tooLong={isTooLong ? howItCouldFit() : null}
            couldGo={whatCouldGo()}
          />
        </div>
      </div>
    </>
  );
}
