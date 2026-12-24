"use client";

import { ArrowDown, ArrowUp, Pencil, type LucideIcon } from "lucide-react";
import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import type { CvPart, Design, DesignPage } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { callPart, headingOf, LONGEST_HEADING, movePart, PART_NAMES, partsOf, usualHeading, type Headed } from "@/lib/design";

import type { Set } from "./type-cards";

/** The parts of a CV from top to bottom, each with what stands above it on paper. */
export function PartsList({ page, design, set }: { page: DesignPage; design: Design; set: Set }) {
  const id = useId();
  const list = useRef<HTMLOListElement>(null);
  const [renaming, setRenaming] = useState<Headed | null>(null);
  const [said, setSaid] = useState("");
  const parts = partsOf(page, design);
  const nameOf = (part: CvPart) => (part === "own" ? page.own.join(", ") : headingOf(page, design, part));

  function move(part: CvPart, by: -1 | 1) {
    const place = parts.indexOf(part) + by;
    if (!parts[place]) return;
    set("order", movePart(page, design, part, by));
    setSaid(`${nameOf(part)} is number ${place + 1} of ${parts.length} now.`);
  }

  function close(part: Headed) {
    setRenaming(null);
    // The field is gone, so the focus goes back to where they came from.
    requestAnimationFrame(() => list.current?.querySelector<HTMLElement>(`[data-rename="${part}"]`)?.focus());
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
      <Row key={part} name={heading} what={PART_NAMES[part]}>
        <Tool label={`Change the heading ${heading}`} icon={Pencil} rename={part} onClick={() => setRenaming(part)} />
        {tools}
      </Row>
    );
  }

  return (
    <div className="space-y-2">
      <div className="flex min-h-8 items-center justify-between gap-4">
        <div className="space-y-1">
          <p id={id} className="text-sm font-medium text-fg">
            Sections
          </p>
          <p className="text-xs leading-relaxed text-fg-muted">
            Move them up or down, or change what the headings say.
          </p>
        </div>
        {design.order ? (
          <Button size="sm" variant="ghost" className="shrink-0" onClick={() => set("order", null)}>
            Usual order
          </Button>
        ) : null}
      </div>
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
            <Row key={part} name={name} what={PART_NAMES.own}>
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

function Row({ name, what, children }: { name: string; what: string; children: ReactNode }) {
  return (
    <li className="flex items-center justify-between gap-3 py-1 pl-3 pr-1.5 text-sm text-fg">
      <span className="flex min-w-0 flex-wrap items-baseline gap-x-2 [overflow-wrap:anywhere]">
        {name}
        {what !== name ? <span className="text-xs text-fg-muted">{what}</span> : null}
      </span>
      <span className="flex shrink-0">{children}</span>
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
