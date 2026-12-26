"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ArrowDown, ArrowUp, ArrowUpRight, Ellipsis, Eye, EyeOff, Pencil, Plus, Trash2 } from "lucide-react";
import { useId, useImperativeHandle, useRef, useState, type ReactNode, type Ref } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { Chip } from "@/components/ui/chip";
import { Dotted } from "@/components/ui/dotted";
import { FieldError } from "@/components/ui/field";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { useFocusSoon } from "@/components/ui/use-focus-soon";
import type { LineRange, ProfileItemInput } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import { bareLink } from "@/lib/paper";
import { dateRange, errorForItem, KINDS, mostEntries, whatToCheck, type EditableItem, type ListKind } from "@/lib/profile";

import { ItemForm, type ItemField, type ItemFormHandle, type ItemStart } from "./item-form";

function EntryMenu({
  name,
  isFirst,
  isLast,
  isOnCv,
  disabled,
  onMove,
  onKeepOff,
  onRemove,
}: {
  name: string;
  isFirst: boolean;
  isLast: boolean;
  isOnCv: boolean;
  disabled: boolean;
  onMove: (step: -1 | 1) => void;
  onKeepOff?: (off: boolean) => void;
  onRemove: () => void;
}) {
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger asChild>
        <Button variant="ghost" size="icon" disabled={disabled} aria-label={`More for ${name}`}>
          <Ellipsis aria-hidden="true" />
        </Button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className={cn(menuContentClasses, "[&_svg]:size-4")}>
          <DropdownMenu.Item disabled={isFirst} onSelect={() => onMove(-1)} className={menuItemClasses}>
            <ArrowUp aria-hidden="true" />
            Move up
          </DropdownMenu.Item>
          <DropdownMenu.Item disabled={isLast} onSelect={() => onMove(1)} className={menuItemClasses}>
            <ArrowDown aria-hidden="true" />
            Move down
          </DropdownMenu.Item>
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          {onKeepOff ? (
            <DropdownMenu.Item onSelect={() => onKeepOff(isOnCv)} className={menuItemClasses}>
              {isOnCv ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
              {isOnCv ? "Keep off my CV" : "Put on my CV"}
            </DropdownMenu.Item>
          ) : null}
          <DropdownMenu.Item onSelect={onRemove} className={menuItemClasses}>
            <Trash2 aria-hidden="true" />
            Remove
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

/** The lines of the CV that an entry came from. */
export type Source = {
  text: string[];
  /** Marks the lines in the panel next to the form. */
  show: (lines: LineRange) => void;
};

function SourceLines({ lines, source }: { lines: LineRange; source: Source }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-2">
      <button
        type="button"
        onClick={() => {
          setOpen(!open);
          source.show(lines);
        }}
        className="rounded font-mono text-xs text-fg-muted underline decoration-dotted underline-offset-4 hover:text-fg"
      >
        {lines.first === lines.last ? `Line ${lines.first}` : `Lines ${lines.first} to ${lines.last}`} of your CV
      </button>
      {/* Narrow screens have no room for the panel, so the lines show up right here. */}
      {open ? (
        <p className="mt-2 whitespace-pre-line border-l-2 border-hue bg-hue/10 px-3 py-2 text-xs leading-relaxed text-fg [overflow-wrap:anywhere] lg:hidden">
          {source.text.slice(lines.first - 1, lines.last).join("\n")}
        </p>
      ) : null}
    </div>
  );
}

function Entry({
  kind,
  item,
  problem,
  actions,
  source,
}: {
  kind: ListKind;
  item: EditableItem;
  problem?: string;
  actions: ReactNode;
  source?: Source;
}) {
  const dates = dateRange(item);
  const check = whatToCheck(kind, item.unsure);
  // On the CV, too, one line is a paragraph there and several are a list.
  const isParagraph = kind === "own" && item.highlights.length === 1;

  return (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 space-y-0.5">
          {dates ? <p className="font-mono text-xs text-fg-muted">{dates}</p> : null}
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <h3 className="font-semibold leading-snug text-fg [overflow-wrap:anywhere]">{item.title}</h3>
            {item.on_cv ? null : <Chip>Not on your CV</Chip>}
          </div>
          {item.organization || item.location ? (
            <Dotted className="text-sm text-fg-muted">
              {item.organization}
              {item.location}
            </Dotted>
          ) : null}
        </div>
        <div className="-mr-1 -mt-1 flex shrink-0">{actions}</div>
      </div>
      {isParagraph ? (
        <p className="mt-1 text-sm leading-relaxed text-fg-muted [overflow-wrap:anywhere]">{item.highlights[0]}</p>
      ) : item.highlights.length ? (
        <ul className="mt-2 list-disc space-y-1 pl-4 text-sm leading-relaxed text-fg-muted marker:text-fg-muted/60">
          {item.highlights.map((point, index) => (
            <li key={index} className="[overflow-wrap:anywhere]">
              {point}
            </li>
          ))}
        </ul>
      ) : null}
      {item.url ? (
        <a
          href={item.url}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-2 flex w-fit max-w-full items-center gap-1 text-sm text-accent-text underline-offset-4 hover:underline"
        >
          <span className="truncate">{bareLink(item.url)}</span>
          <ArrowUpRight className="size-3.5 shrink-0" aria-hidden="true" />
          <span className="sr-only">(opens in a new tab)</span>
        </a>
      ) : null}
      {check ? (
        <p className="mt-2">
          <CheckNote>{check}</CheckNote>
        </p>
      ) : null}
      {problem ? (
        <div className="mt-2">
          <FieldError>{problem}</FieldError>
        </div>
      ) : null}
      {item.lines && source ? <SourceLines lines={item.lines} source={source} /> : null}
    </>
  );
}

/** For what's elsewhere on the page and leads to a field of an entry, or to a new one. */
export type ItemsHandle = {
  open: (index: number, field: ItemField, word?: string | null) => void;
  add: (heading?: string) => void;
};

/**
 * One list on the profile, such as all jobs. Entries are edited in place, one at a time.
 *
 * `onSave` gets the whole new list. On the profile page that stores it. On the review page it
 * only changes the draft.
 */
export function ItemsSection({
  kind,
  items,
  onSave,
  onKeepOff,
  submitLabel = "Save",
  problems = {},
  onEditingChange,
  source,
  id,
  ref,
}: {
  kind: ListKind;
  items: EditableItem[];
  onSave: (items: EditableItem[]) => Promise<void> | void;
  /** Keep one off their CV, or put it on it again. */
  onKeepOff?: (item: EditableItem, off: boolean) => Promise<void>;
  submitLabel?: string;
  /** What's wrong with an entry, by its place in the list. */
  problems?: Record<number, string>;
  onEditingChange?: (editing: boolean) => void;
  /** For entries that came out of a CV. */
  source?: Source;
  id?: string;
  ref?: Ref<ItemsHandle>;
}) {
  const words = KINDS[kind];
  const isOwn = kind === "own";
  const [editing, setEditing] = useState<number | "new" | null>(null);
  // What a new one is called to begin with.
  const [heading, setHeading] = useState("");
  const [startAt, setStartAt] = useState<ItemStart | null>(null);
  // What someone did last, and could take back.
  const [last, setLast] = useState<{ did: "removed" | "kept off"; item: EditableItem; index: number } | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();
  const titleId = useId();
  const card = useRef<HTMLElement>(null);
  const focusSoon = useFocusSoon(card);
  const form = useRef<ItemFormHandle>(null);

  function edit(next: number | "new" | null) {
    setEditing(next);
    setHeading("");
    setStartAt(null);
    setError(undefined);
    onEditingChange?.(next !== null);
    const lines = typeof next === "number" ? items[next]?.lines : null;
    if (lines) source?.show(lines);
  }

  useImperativeHandle(ref, () => ({
    open(index, field, word) {
      if (!items[index]) return;
      // The changes in another one would be gone.
      const isHeld = editing !== index && form.current?.hasChanges;
      if (editing !== index && !isHeld) edit(index);
      setStartAt({ field: isHeld ? "save" : field, word });
    },
    add(next = "") {
      if (form.current?.hasChanges) return setStartAt({ field: "save" });
      edit("new");
      setHeading(next);
    },
  }));

  function close() {
    const back = editing === "new" ? "add" : `edit-${editing}`;
    edit(null);
    // The form is gone, so the keyboard goes back to the button that opened it.
    focusSoon(`[data-focus="${back}"]`);
  }

  async function store(next: EditableItem[], index: number) {
    try {
      await onSave(next);
    } catch (reason) {
      throw errorForItem(reason, index, isOwn ? "sections" : "items");
    }
    setLast(null);
    close();
  }

  /** On top, where the latest job belongs. Of their own sections, none is the latest. */
  const add = (item: ProfileItemInput) => (isOwn ? store([...items, item], items.length) : store([item, ...items], 0));

  function submit(index: number, changed: ProfileItemInput) {
    const next = [...items];
    next[index] = { ...changed, lines: items[index]?.lines, unsure: [] };
    return store(next, index);
  }

  /** Whether it worked. */
  async function attempt(change: () => Promise<void> | void): Promise<boolean> {
    setPending(true);
    setError(undefined);
    try {
      await change();
      return true;
    } catch (reason) {
      setError(messageOf(reason));
      return false;
    } finally {
      setPending(false);
    }
  }

  function move(index: number, step: -1 | 1) {
    const next = [...items];
    [next[index], next[index + step]] = [next[index + step], next[index]];
    setLast(null);
    void attempt(() => onSave(next));
  }

  async function remove(index: number) {
    const item = items[index];
    if (await attempt(() => onSave(items.filter((_, other) => other !== index)))) {
      setLast({ did: "removed", item, index });
    }
  }

  async function keepOff(index: number, off: boolean) {
    const item = items[index];
    if (await attempt(() => onKeepOff?.(item, off))) setLast(off ? { did: "kept off", item, index } : null);
  }

  async function undo() {
    if (!last) return;
    const { did, item, index } = last;
    const back = did === "removed" ? () => onSave(items.toSpliced(index, 0, item)) : () => onKeepOff?.(item, false);
    if (await attempt(back)) setLast(null);
  }

  const isEmpty = items.length === 0 && editing === null;
  const fresh =
    editing === "new" ? (
      <ItemForm
        key={heading}
        ref={form}
        kind={kind}
        item={null}
        heading={heading}
        taken={isOwn ? items.map(({ title }) => title) : undefined}
        startAt={startAt}
        submitLabel={submitLabel}
        onSubmit={add}
        onCancel={close}
      />
    ) : null;

  return (
    <Card ref={card} id={id} data-kind={kind} aria-labelledby={titleId} className="scroll-mt-24">
      <CardHeader
        id={titleId}
        title={words.heading}
        description={isOwn || isEmpty ? words.empty : undefined}
        alone={isEmpty}
        stacks={isOwn}
        action={
          editing === null && items.length < mostEntries(kind) ? (
            <Button variant="secondary" size="sm" onClick={() => edit("new")} disabled={pending} data-focus="add">
              <Plus aria-hidden="true" />
              {words.add}
            </Button>
          ) : null
        }
      />
      {fresh && !isOwn ? <div className={cn(items.length > 0 && "mb-6")}>{fresh}</div> : null}
      {items.length ? (
        <ol aria-label={words.heading}>
          {items.map((item, index) => (
            <li key={`${index}-${item.title}`} className="relative pb-8 pl-7 last:pb-0">
              {index < items.length - 1 ? (
                <span className="absolute left-[0.3125rem] top-3 h-full w-px bg-line" aria-hidden="true" />
              ) : null}
              <span
                className={cn(
                  "absolute left-0 top-1.5 size-[0.6875rem] rounded-full",
                  item.is_current ? "bg-hue" : "border-2 border-field bg-fill",
                )}
                aria-hidden="true"
              />
              {editing === index ? (
                <ItemForm
                  ref={form}
                  kind={kind}
                  item={item}
                  taken={isOwn ? items.flatMap(({ title }, other) => (other === index ? [] : [title])) : undefined}
                  unsure={item.unsure}
                  startAt={startAt}
                  submitLabel={submitLabel}
                  onSubmit={(changed) => submit(index, changed)}
                  onCancel={close}
                />
              ) : (
                <Entry
                  kind={kind}
                  item={item}
                  problem={problems[index]}
                  source={source}
                  actions={
                    editing === null ? (
                      <>
                        <Button
                          variant="ghost"
                          size="icon"
                          disabled={pending}
                          onClick={() => edit(index)}
                          aria-label={`Edit ${item.title}`}
                          data-focus={`edit-${index}`}
                          data-problem={problems[index] ? "" : undefined}
                        >
                          <Pencil aria-hidden="true" />
                        </Button>
                        <EntryMenu
                          name={item.title}
                          isFirst={index === 0}
                          isLast={index === items.length - 1}
                          isOnCv={item.on_cv}
                          disabled={pending}
                          onMove={(step) => move(index, step)}
                          onKeepOff={onKeepOff && ((off) => void keepOff(index, off))}
                          onRemove={() => void remove(index)}
                        />
                      </>
                    ) : null
                  }
                />
              )}
            </li>
          ))}
        </ol>
      ) : null}
      {fresh && isOwn ? <div className={cn(items.length > 0 && "mt-6")}>{fresh}</div> : null}
      <div role="status" aria-live="polite">
        {last && editing === null ? (
          <p className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-4 text-sm text-fg-muted">
            <span className="[overflow-wrap:anywhere]">
              {last.did === "removed"
                ? `Removed ${last.item.title}.`
                : `${last.item.title} is off your CV${isOwn ? "." : ", and still counts for matches and letters."}`}
            </span>
            <button
              type="button"
              onClick={() => void undo()}
              disabled={pending}
              className="font-medium text-accent-text underline-offset-4 hover:underline"
            >
              Undo
            </button>
          </p>
        ) : null}
      </div>
      {error ? (
        <div className="mt-4">
          <FieldError>{error}</FieldError>
        </div>
      ) : null}
    </Card>
  );
}
