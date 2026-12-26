"use client";

import { ArrowDown, ArrowUp, ChevronDown, Pencil, type LucideIcon } from "lucide-react";
import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { useFocusSoon } from "@/components/ui/use-focus-soon";
import type { CvPart, CvPiece, Design, DesignPage } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import {
  callPart,
  hasOwnHeadings,
  headingOf,
  LONGEST_HEADING,
  movePart,
  PART_NAMES,
  partsOf,
  quoted,
  uploadedHeadings,
  usualHeading,
  withUploadedHeadings,
  withUsualHeadings,
  type Headed,
} from "@/lib/design";

import { PiecesList, type KeepOff } from "./pieces-list";
import type { Set } from "./type-cards";

/** The parts of a CV from top to bottom, each with what stands above it on paper and what's in it. */
export function PartsList({
  page,
  design,
  set,
  keepOff,
}: {
  page: DesignPage;
  design: Design;
  set: Set;
  keepOff: KeepOff;
}) {
  const id = useId();
  const title = useRef<HTMLParagraphElement>(null);
  const list = useRef<HTMLOListElement>(null);
  const focusSoon = useFocusSoon(list);
  const [renaming, setRenaming] = useState<Headed | null>(null);
  const [said, setSaid] = useState("");
  const parts = partsOf(page, design);
  const uploaded = uploadedHeadings(page, design);
  const piecesOf = (part: CvPart | "summary") => page.pieces.filter((piece) => piece.part === part);
  const nameOf = (part: CvPart) => {
    if (part !== "own") return headingOf(page, design, part);
    const headings = piecesOf(part).filter(({ on_cv }) => on_cv).map(({ name }) => name);
    return headings.join(", ") || PART_NAMES.own;
  };

  function move(part: CvPart, by: -1 | 1) {
    const place = parts.indexOf(part) + by;
    if (!parts[place]) return;
    set("order", movePart(page, design, part, by));
    setSaid(`${nameOf(part)} is number ${place + 1} of ${parts.length} now.`);
  }

  /** For a button that goes away with what it does. */
  function setAll<Key extends "order" | "called">(key: Key, value: Design[Key], says: string) {
    set(key, value);
    setSaid(says);
    title.current?.focus();
  }

  function close(part: Headed) {
    setRenaming(null);
    // The field is gone, so the focus goes back to where they came from.
    focusSoon(`[data-rename="${part}"]`);
  }

  function rename(part: Headed, heading: string) {
    const called = callPart(page, design, part, heading);
    set("called", called);
    setSaid(`The heading is ${headingOf(page, { ...design, called }, part)} now.`);
    close(part);
  }

  function headed(part: Headed, tools?: ReactNode) {
    const heading = headingOf(page, design, part);
    return renaming === part ? (
      <li key={part}>
        <HeadingForm
          name={PART_NAMES[part]}
          heading={heading}
          usual={usualHeading(page, design, part)}
          onDone={(next) => rename(part, next)}
          onCancel={() => close(part)}
        />
      </li>
    ) : (
      <Row key={part} name={heading} what={PART_NAMES[part]} pieces={piecesOf(part)} keepOff={keepOff}>
        <Tool label={`Change the heading ${heading}`} icon={Pencil} rename={part} onClick={() => setRenaming(part)} />
        {tools}
      </Row>
    );
  }

  return (
    <div id="sections" className="scroll-mt-24 space-y-2 max-lg:scroll-mt-[calc(40dvh+9.5rem)]">
      <div className="flex min-h-8 flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <div className="min-w-0 flex-1 basis-64 space-y-1">
          <p ref={title} id={id} tabIndex={-1} className="text-sm font-medium text-fg outline-none">
            Sections
          </p>
          <p className="text-xs leading-relaxed text-fg-muted">
            Move them, change what the headings say, or open one to choose what&apos;s on your CV.
          </p>
        </div>
        <span className="flex max-sm:-ml-3">
          {hasOwnHeadings(page, design) ? (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setAll("called", withUsualHeadings(page, design), "The headings are the usual ones now.")}
            >
              Usual headings
            </Button>
          ) : null}
          {design.order ? (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setAll("order", null, "The sections are in their usual order now.")}
            >
              Usual order
            </Button>
          ) : null}
        </span>
      </div>
      {uploaded.length ? (
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-lg px-4 py-3 text-sm ring-1 ring-line">
          <p className="min-w-0 flex-1 basis-60 leading-relaxed text-fg">
            The CV you uploaded says {quoted(uploaded)}.
          </p>
          <Button
            size="sm"
            variant="secondary"
            onClick={() =>
              setAll("called", withUploadedHeadings(page, design), "The headings are those of the CV you uploaded now.")
            }
          >
            Use {uploaded.length === 1 ? "this heading" : "these headings"}
          </Button>
        </div>
      ) : null}
      <ol ref={list} aria-labelledby={id} className="divide-y divide-line rounded-lg ring-1 ring-line">
        {page.summary ? headed("summary") : null}
        {parts.map((part, index) => {
          const name = nameOf(part);
          const tools = (
            <>
              <Tool label={`Move ${name} up`} icon={ArrowUp} end={index === 0} onClick={() => move(part, -1)} />
              <Tool
                label={`Move ${name} down`}
                icon={ArrowDown}
                end={index === parts.length - 1}
                onClick={() => move(part, 1)}
              />
            </>
          );
          return part === "own" ? (
            <Row key={part} name={name} what={PART_NAMES.own} pieces={piecesOf(part)} keepOff={keepOff}>
              <ButtonLink
                variant="ghost"
                size="icon"
                href="/profile#own"
                aria-label="Change your own sections on your profile"
                title="Change them on your profile"
              >
                <Pencil aria-hidden="true" />
              </ButtonLink>
              {tools}
            </Row>
          ) : (
            headed(part, tools)
          );
        })}
      </ol>
      <p role="status" className="sr-only">
        {said}
      </p>
    </div>
  );
}

function Row({
  name,
  what,
  pieces,
  keepOff,
  children,
}: {
  name: string;
  what: string;
  /** What can be on the CV or not. Nobody picks single skills here. */
  pieces: CvPiece[];
  keepOff: KeepOff;
  children: ReactNode;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const on = pieces.filter((piece) => piece.on_cv).length;
  const label = (
    <span className="flex min-w-0 flex-wrap items-baseline gap-x-2 [overflow-wrap:anywhere]">
      {name} {what !== name ? <span className="text-xs text-fg-muted">{what}</span> : null}
    </span>
  );
  return (
    <li className="text-sm text-fg">
      <div className="flex items-center justify-between gap-3 py-1 pl-3 pr-1.5">
        {pieces.length ? (
          <button
            type="button"
            aria-expanded={open}
            aria-controls={open ? id : undefined}
            onClick={() => setOpen(!open)}
            className={cn(
              "group flex min-h-8 min-w-0 items-center gap-2 rounded-md text-left",
              // Nothing of it shows on the CV then.
              !on && "text-fg-muted",
            )}
          >
            {label}{" "}
            <span className="flex shrink-0 items-center gap-0.5 text-xs text-fg-muted transition-colors group-hover:text-fg">
              {on === pieces.length ? on : `${on} of ${pieces.length}`} <span className="sr-only">on your CV</span>
              <ChevronDown className={cn("size-3.5 transition-transform", open && "rotate-180")} aria-hidden="true" />
            </span>
          </button>
        ) : (
          label
        )}
        <span className="flex shrink-0">{children}</span>
      </div>
      {open ? <PiecesList id={id} name={name} pieces={pieces} keepOff={keepOff} /> : null}
    </li>
  );
}

function Tool({
  label,
  icon: Icon,
  end = false,
  rename,
  onClick,
}: {
  label: string;
  icon: LucideIcon;
  /** It can't go any further. A button that's switched off would lose the focus. */
  end?: boolean;
  /** The part whose heading it changes. */
  rename?: Headed;
  onClick: () => void;
}) {
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={label}
      title={label}
      aria-disabled={end}
      data-rename={rename}
      onClick={onClick}
      className={cn(end && "pointer-events-none opacity-30")}
    >
      <Icon aria-hidden="true" />
    </Button>
  );
}

function HeadingForm({
  name,
  heading,
  usual,
  onDone,
  onCancel,
}: {
  /** What we call the part. */
  name: string;
  heading: string;
  usual: string;
  onDone: (heading: string) => void;
  onCancel: () => void;
}) {
  const id = useId();
  const [text, setText] = useState(heading);

  function submit(event: FormEvent) {
    event.preventDefault();
    onDone(text);
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2 p-2">
      <Input
        autoFocus
        aria-label={`Heading for ${name}`}
        aria-describedby={`${id}-hint`}
        maxLength={LONGEST_HEADING}
        placeholder={usual}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onFocus={(event) => event.target.select()}
        onKeyDown={(event) => {
          if (event.key === "Escape") onCancel();
        }}
        className="min-w-0 flex-1 basis-40"
      />
      <span className="flex gap-1">
        <Button type="submit" size="sm">
          Done
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </span>
      <p id={`${id}-hint`} className="basis-full px-1 text-xs text-fg-muted">
        Empty the field to get “{usual}” back.
      </p>
    </form>
  );
}
