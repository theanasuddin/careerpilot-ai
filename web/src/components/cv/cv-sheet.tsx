"use client";

import { EyeOff, Pencil, Plus, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { Fragment, useId, useMemo, useState, type ReactNode, type Ref } from "react";

import { Button } from "@/components/ui/button";
import { Dotted } from "@/components/ui/dotted";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { CvChange, CvDocument, CvEntry, CvForJob, CvText, CvWording, Profile } from "@/lib/api/client";
import { useLeaveOut, useWriteByHand } from "@/lib/api/cvs";
import { cn } from "@/lib/cn";
import { changesById, keysOf, movedUp, paragraphsOf } from "@/lib/cv";
import { designHref } from "@/lib/design";
import { bareLink, contactLine } from "@/lib/paper";

import { DiffText, NEW_CLASSES } from "./diff-text";
import { PlaceContext, Spot, useLastSpot, usePlace } from "./place";
import { Settled, Suggestion } from "./suggestion";
import { WordingEditor } from "./wording-editor";

type Section = CvDocument["sections"][number];
type OwnSection = CvDocument["own_sections"][number];

function useChange(id: string | null): CvChange | undefined {
  const { changes } = usePlace();
  return id === null ? undefined : changes.get(id);
}

/** A row with room for its tool: at the end of it on a phone, and in the margin elsewhere. */
const ROW = "group/row relative pr-9 sm:pr-0";

/** What can be done with a row. It shows up with the mouse or the keyboard, and it's always
 * there on a touch screen. */
function RowTool({
  label,
  icon: Icon,
  onClick,
  pending,
}: {
  label: string;
  icon: LucideIcon;
  onClick: () => void;
  pending?: boolean;
}) {
  const { locked } = usePlace();
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={label}
      title={label}
      disabled={locked || pending}
      onClick={onClick}
      className="absolute -top-0.5 right-0 size-7! opacity-0 transition-opacity before:absolute before:inset-y-0 before:-left-2 before:w-2 focus-visible:opacity-100 disabled:not-pointer-coarse:opacity-0! group-hover/row:opacity-100 sm:-right-9 pointer-coarse:opacity-100"
    >
      <Icon className="size-3.5!" aria-hidden="true" />
    </Button>
  );
}

/** The headline, the summary or a line under a job, with the change that's in its place. */
function Wording({
  kind,
  text: { text, change: id },
  label,
  className,
}: {
  kind: CvWording["kind"];
  text: CvText;
  /** What the pencil is for: "Edit the summary". */
  label: string;
  className?: string;
}) {
  const { applicationId, written, locked } = usePlace();
  const write = useWriteByHand(applicationId);
  const change = useChange(id);
  const [editing, setEditing] = useState(false);
  // What it says on their profile.
  const own = change ? (change.before[0] ?? "") : text;

  function save(said: string) {
    if (said === text && !change) return setEditing(false);
    write.mutate({ kind, line: kind === "line" ? own : "", text: said }, { onSuccess: () => setEditing(false) });
  }

  if (editing) {
    return (
      <Spot>
        <WordingEditor
          kind={kind}
          text={text}
          pending={write.isPending}
          error={write.error}
          onSave={save}
          onCancel={() => {
            write.reset();
            setEditing(false);
          }}
        />
      </Spot>
    );
  }
  if (change?.state === "open") {
    return (
      <Spot className="py-1">
        <Suggestion change={change} onEdit={() => setEditing(true)}>
          <p lang={written} className={className}>
            <DiffText change={change} />
          </p>
        </Suggestion>
      </Spot>
    );
  }
  if (!text && !change) {
    return (
      <Spot>
        <Button size="sm" variant="ghost" disabled={locked} onClick={() => setEditing(true)} className="-ml-3">
          <Plus aria-hidden="true" />
          Add a {kind}
        </Button>
      </Spot>
    );
  }
  return (
    <Spot className={ROW}>
      {text ? (
        <div lang={written} className={cn("space-y-2", className)}>
          {paragraphsOf(text).map((paragraph, index) => (
            <p key={index}>{paragraph}</p>
          ))}
        </div>
      ) : (
        <p lang={written} className={cn("text-fg-muted line-through", className)}>
          {own}
        </p>
      )}
      {change ? <Settled change={change} /> : null}
      {text ? <RowTool label={label} icon={Pencil} onClick={() => setEditing(true)} /> : null}
    </Spot>
  );
}

/** A change to the order of things. What it moves stands right below it. */
function OrderNote({ id, what }: { id: string | null; what: string }) {
  const change = useChange(id);
  if (!change) return null;
  const { first, from } = movedUp(change);
  return (
    <Spot>
      {change.state === "open" ? (
        <Suggestion change={change}>
          <p className="text-sm font-medium text-fg">
            {what === "project" ? `${first} goes first.` : `The ${what} below goes first.`} On your profile it&apos;s {from}.
          </p>
        </Suggestion>
      ) : (
        <Settled change={change} />
      )}
    </Spot>
  );
}

function Lines({ entry }: { entry: CvEntry }) {
  const { changes } = usePlace();
  const own = entry.lines.map(({ text, change }) => (change && changes.get(change)?.before[0]) || text);
  const keys = keysOf(own);
  return (
    <ul className="space-y-1.5">
      {entry.lines.map((line, index) => (
        <li
          key={keys[index]}
          className={cn(
            "relative pl-4",
            // A suggestion has a dot of its own.
            !(line.change && changes.get(line.change)?.state === "open") &&
              "before:absolute before:left-0 before:top-[0.65em] before:size-1 before:rounded-full before:bg-fg-muted",
          )}
        >
          <Wording kind="line" text={line} label="Edit this line" />
        </li>
      ))}
    </ul>
  );
}

/** A job, a project or a degree. */
function Entry({ entry }: { entry: CvEntry }) {
  const { applicationId, written } = usePlace();
  const leaveOut = useLeaveOut(applicationId);
  const change = useChange(entry.left_out ?? entry.put_on);
  const { title, place, when, url } = entry;
  // It isn't on their CV otherwise.
  const isExtra = entry.put_on !== null;
  const isOpen = change?.state === "open";

  if (change?.state === "accepted" && !isExtra) {
    return (
      <Spot>
        <p lang={written} className="text-fg-muted line-through">
          {[title, place].filter(Boolean).join(", ")}
        </p>
        <Settled change={change} />
      </Spot>
    );
  }
  return (
    <div className="space-y-2">
      {change ? (
        <Spot>
          {isOpen ? (
            <Suggestion change={change}>
              <p className="text-sm font-medium text-fg">
                {isExtra ? `${title} isn't on your CV, and could be on this one.` : `This CV can do without ${title}.`}
              </p>
            </Suggestion>
          ) : (
            <Settled change={change} />
          )}
        </Spot>
      ) : null}
      <Spot entry={entry.key} className={ROW}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-4">
          <h4 lang={written} className="font-semibold text-fg">
            {isExtra && isOpen ? <ins className={NEW_CLASSES}>{title}</ins> : title}
          </h4>
          {when ? <p className="text-sm text-fg-muted">{when}</p> : null}
        </div>
        {place || url ? (
          <Dotted className="text-sm text-fg-muted">
            {place}
            {url ? (
              <a href={url} target="_blank" rel="noopener noreferrer" className="underline-offset-4 hover:text-fg hover:underline">
                {bareLink(url)}
              </a>
            ) : null}
          </Dotted>
        ) : null}
        {isOpen || isExtra ? null : (
          <RowTool
            label={`Leave ${title} out of this CV`}
            icon={EyeOff}
            pending={leaveOut.isPending}
            onClick={() => leaveOut.mutate({ key: entry.key, leftOut: true })}
          />
        )}
        <Problem error={leaveOut.error} />
      </Spot>
      <OrderNote id={entry.order} what="point" />
      {entry.lines.length ? <Lines entry={entry} /> : null}
    </div>
  );
}

function Part({ title, language, children }: { title: string; language: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <h3 lang={language} className="border-b border-line pb-1 text-base font-semibold text-fg">
        {title}
      </h3>
      {children}
    </section>
  );
}

function Skills({ cv, leftOut }: { cv: CvDocument; leftOut: number }) {
  const { applicationId } = usePlace();
  const change = useChange(cv.skills_change);
  const open = change?.state === "open";
  const added = new Set(open ? change.after.filter((name) => !change.before.includes(name)) : []);
  const skills = (
    <p>
      {cv.skills.map((name, index) => (
        <Fragment key={name}>
          {index ? ", " : null}
          {added.has(name) ? <ins className={NEW_CLASSES}>{name}</ins> : name}
        </Fragment>
      ))}
    </p>
  );
  return (
    <Part title={cv.skills_heading} language={cv.language}>
      <Spot>
        {open ? (
          <Suggestion change={change}>
            {skills}
            <p className="text-sm leading-relaxed text-fg-muted">
              <span className="font-medium text-fg">Yours:</span> {change.before.join(", ")}
            </p>
          </Suggestion>
        ) : (
          <>
            {skills}
            {change ? <Settled change={change} /> : null}
          </>
        )}
      </Spot>
      {leftOut ? (
        <p className="text-sm text-fg-muted">
          {leftOut === 1 ? "One more isn't" : `${leftOut} more aren't`} on it, because{" "}
          <Link href={`${designHref(applicationId)}#cv`} className="underline underline-offset-2 hover:text-fg">
            your design
          </Link>{" "}
          has the best {cv.skills.length}.
        </p>
      ) : null}
    </Part>
  );
}

function ProfileSection({ section, language }: { section: Section; language: string }) {
  const keys = keysOf(section.entries.map(({ key }) => key));
  return (
    <Part title={section.heading} language={language}>
      <OrderNote id={section.order} what="project" />
      <div className="space-y-5">
        {section.entries.map((entry, index) => (
          <Entry key={keys[index]} entry={entry} />
        ))}
      </div>
    </Part>
  );
}

/** Interests, references or something else with a heading of their own. */
function OwnPart({ section, language }: { section: OwnSection; language: string }) {
  const { applicationId, written } = usePlace();
  const leaveOut = useLeaveOut(applicationId);
  const { key, heading, lines, left_out, put_on } = section;
  const change = useChange(left_out ?? put_on);

  if (change && !put_on) {
    return (
      <Spot>
        <p lang={language} className="text-fg-muted line-through">
          {heading}
        </p>
        <Settled change={change} />
      </Spot>
    );
  }
  return (
    <Part title={heading} language={language}>
      <Spot entry={key} className={ROW}>
        <div lang={written} className="space-y-1.5">
          {lines.map((line, index) => (
            <p key={index}>{line}</p>
          ))}
        </div>
        {change ? (
          <Settled change={change} />
        ) : (
          <RowTool
            label={`Leave ${heading} out of this CV`}
            icon={EyeOff}
            pending={leaveOut.isPending}
            onClick={() => leaveOut.mutate({ key, leftOut: true })}
          />
        )}
        <Problem error={leaveOut.error} />
      </Spot>
    </Part>
  );
}

/** What they keep off their CV, for the job that needs it after all. */
function AlsoOnProfile({ things, onPut }: { things: CvDocument["not_on_it"]; onPut: (key: string) => void }) {
  const { applicationId, locked } = usePlace();
  const leaveOut = useLeaveOut(applicationId);
  const titleId = useId();

  function putOn(key: string) {
    onPut(key);
    leaveOut.mutate({ key, leftOut: false });
  }

  if (!things.length) return null;
  return (
    <section aria-labelledby={titleId} className="space-y-3 rounded-xl border border-dashed border-line p-4 md:px-6">
      <h2 id={titleId} className="text-sm text-fg-muted">
        On your profile, and not on your CV
      </h2>
      <ul className="flex flex-wrap gap-2">
        {things.map(({ key, name }) => (
          <li key={key} className="max-w-full">
            <Button
              variant="secondary"
              size="sm"
              aria-label={`Put ${name} on this CV`}
              title={`Put ${name} on this CV`}
              disabled={locked || leaveOut.isPending}
              onClick={() => putOn(key)}
              className="max-w-full"
            >
              <Plus aria-hidden="true" />
              <span className="truncate">{name}</span>
            </Button>
          </li>
        ))}
      </ul>
      <Problem error={leaveOut.error} />
    </section>
  );
}

/** The CV for one job, with every change in its place. */
export function CvSheet({
  applicationId,
  cv,
  profile,
  ref,
}: {
  applicationId: string;
  cv: CvForJob;
  profile: Profile;
  ref?: Ref<HTMLElement>;
}) {
  const last = useLastSpot();
  const [arriving, setArriving] = useState<string | null>(null);
  useOnLeave(() => setArriving(null));
  const place = useMemo(
    () => ({
      applicationId,
      written: cv.cv.written,
      changes: changesById(cv),
      locked: cv.status === "writing",
      last,
      arriving,
    }),
    [applicationId, cv, last, arriving],
  );
  const { headline, summary, skills, sections, languages, own_sections: own, language } = cv.cv;
  return (
    <PlaceContext value={place}>
      <article
        ref={ref}
        aria-label="Your CV for this job"
        className="space-y-7 rounded-lg bg-input px-5 py-7 text-[0.9375rem] leading-relaxed text-fg ring-1 ring-line [overflow-wrap:anywhere] sm:px-10 sm:py-10"
      >
        <header className="space-y-1">
          {profile.full_name ? (
            <p className="text-2xl font-bold leading-tight">{profile.full_name}</p>
          ) : (
            <p className="text-fg-muted">
              Your name goes here.{" "}
              <Link href="/profile" className="font-medium text-accent-text underline-offset-4 hover:underline">
                Add it on your profile
              </Link>
            </p>
          )}
          <Wording kind="headline" text={headline} label="Edit the headline" className="text-base" />
          <Dotted className="pt-1 text-sm text-fg-muted">{contactLine(profile)}</Dotted>
        </header>
        <Wording kind="summary" text={summary} label="Edit the summary" />
        {skills.length ? <Skills cv={cv.cv} leftOut={cv.skills_left_out} /> : null}
        {sections.map((section) => (
          <ProfileSection key={section.kind} section={section} language={language} />
        ))}
        {languages.length ? (
          <Part title={cv.cv.languages_heading} language={language}>
            {/* Finnish and Swedish write them small. */}
            <p lang={language} className="first-letter:uppercase">
              {languages.join(", ")}
            </p>
          </Part>
        ) : null}
        {own.map((section) => (
          <OwnPart key={section.key} section={section} language={language} />
        ))}
      </article>
      <AlsoOnProfile things={cv.cv.not_on_it} onPut={setArriving} />
    </PlaceContext>
  );
}
