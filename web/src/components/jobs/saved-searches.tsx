"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { BookmarkPlus, LoaderCircle, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, type FormEvent, type RefObject } from "react";

import { Button } from "@/components/ui/button";
import { DialogPanel } from "@/components/ui/dialog";
import { describedBy, Field, Input } from "@/components/ui/field";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { SavedSearch } from "@/lib/api/client";
import { ApiError, messageOf } from "@/lib/api/errors";
import { useDeleteSearch, useLookedAtSearch, useSaveSearch } from "@/lib/api/searches";
import { cn } from "@/lib/cn";
import { type JobFilters, NO_FILTERS } from "@/lib/jobs";
import { isSameSearch, MAX_NAME, searchFor, searchHref, toSearch } from "@/lib/searches";

const tabClasses = "flex shrink-0 items-baseline gap-2 border-b-2 pb-2.5 text-sm transition-colors";

function Tab({ href, active, children }: { href: string; active: boolean; children: string }) {
  return (
    <Link
      href={href}
      scroll={false}
      aria-current={active ? "page" : undefined}
      className={cn("rounded-sm", active ? "font-medium text-fg" : "text-fg-muted hover:text-fg")}
    >
      {children}
    </Link>
  );
}

/** The searches someone keeps, as views of the page. The numbers open only what's new in them. */
export function SearchTabs({
  searches,
  filters,
  tabs,
}: {
  searches: SavedSearch[];
  filters: JobFilters;
  tabs: RefObject<HTMLElement | null>;
}) {
  const looked = useLookedAtSearch();
  const current = searchFor(filters, searches);
  const everything = isSameSearch(filters, NO_FILTERS);

  // On a phone the one they're at may lie outside the row.
  useEffect(() => {
    const tab = tabs.current?.querySelector<HTMLElement>("[aria-current]")?.parentElement;
    if (tab) tab.parentElement!.scrollLeft = tab.offsetLeft - 24;
  }, [tabs, current?.id]);

  return (
    <nav
      ref={tabs}
      aria-label="Your searches"
      // The line is a background, so that the red one of a tab can lie on it. The padding is for
      // the focus ring, which the scrolling would cut off.
      className="relative -mx-1 -mt-1 mb-5 flex gap-6 overflow-x-auto bg-[linear-gradient(var(--cp-line),var(--cp-line))] bg-[length:calc(100%-0.5rem)_1px] bg-bottom bg-no-repeat px-1 pt-1 [scrollbar-width:none]"
    >
      <div className={cn(tabClasses, everything ? "border-hue" : "border-transparent")}>
        <Tab href="/jobs" active={everything}>
          All jobs
        </Tab>
      </div>
      {searches.map((search) => (
        <div
          key={search.id}
          className={cn(tabClasses, search === current ? "border-hue" : "border-transparent")}
        >
          <Tab href={searchHref(search)} active={search === current}>
            {search.name}
          </Tab>
          {search.new_jobs ? (
            <Link
              href={searchHref(search, "new")}
              scroll={false}
              onClick={() => looked.mutate(search.id)}
              className="rounded-sm text-xs font-medium tabular-nums text-success underline-offset-4 hover:underline"
            >
              {search.new_jobs.toLocaleString("en")} new
              <span className="sr-only"> in {search.name}</span>
            </Link>
          ) : null}
        </div>
      ))}
    </nav>
  );
}

function SaveForm({
  filters,
  suggestion,
  searches,
  onSaved,
}: {
  filters: JobFilters;
  suggestion: string;
  searches: SavedSearch[];
  onSaved: () => void;
}) {
  const [name, setName] = useState(suggestion);
  const save = useSaveSearch();
  const error = save.error instanceof ApiError ? (save.error.fields.name ?? save.error.message) : messageOf(save.error);
  const same = searches.find((search) => search.name.toLowerCase() === name.trim().toLowerCase());
  const hint = same ? "You have a search with this name. Its filters will change to these." : undefined;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) save.mutate({ name: name.trim(), filters: toSearch(filters) }, { onSuccess: onSaved });
  }

  return (
    <form onSubmit={submit} className="space-y-5" noValidate>
      <Field id="search-name" label="Name" hint={hint} error={error}>
        <Input
          id="search-name"
          value={name}
          maxLength={MAX_NAME}
          autoComplete="off"
          autoFocus
          onChange={(event) => setName(event.target.value)}
          onFocus={(event) => event.target.select()}
          disabled={save.isPending}
          {...describedBy("search-name", { hint, error })}
        />
      </Field>
      <div className="flex justify-end gap-2">
        <Dialog.Close asChild>
          <Button variant="ghost">Cancel</Button>
        </Dialog.Close>
        <Button type="submit" disabled={save.isPending || !name.trim()}>
          {save.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save
        </Button>
      </div>
    </form>
  );
}

/** Keeps the filters under a name, or lets go of them. The filters themselves stay as they are,
 * so a search that's deleted by mistake can be saved again. */
export function KeepSearch({
  filters,
  suggestion,
  searches,
  tabs,
}: {
  filters: JobFilters;
  suggestion: string;
  searches: SavedSearch[];
  tabs: RefObject<HTMLElement | null>;
}) {
  const [open, setOpen] = useState(false);
  const remove = useDeleteSearch();
  const current = searchFor(filters, searches);
  useOnLeave(() => setOpen(false));

  return (
    <>
      <Button
        variant="ghost"
        size="sm"
        className="rounded-full"
        onClick={() => {
          if (!current) setOpen(true);
          // It isn't disabled meanwhile, because it would lose the focus.
          else if (!remove.isPending) remove.mutate(current.id);
        }}
      >
        {current ? <Trash2 aria-hidden="true" /> : <BookmarkPlus aria-hidden="true" />}
        {current ? "Delete this search" : "Save this search"}
      </Button>
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <DialogPanel
          title="Save this search"
          description="It stays at the top of this page and says how many jobs are new in it."
          className="top-[20dvh] max-w-md"
          onCloseAutoFocus={(event) => {
            const tab = tabs.current?.querySelector<HTMLElement>("[aria-current]");
            if (!tab) return;
            // It's saved, and the button they came from would delete it now.
            event.preventDefault();
            tab.focus();
          }}
        >
          <SaveForm
            filters={filters}
            suggestion={suggestion}
            searches={searches}
            onSaved={() => setOpen(false)}
          />
        </DialogPanel>
      </Dialog.Root>
    </>
  );
}
