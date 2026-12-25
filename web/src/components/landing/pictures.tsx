import { CalendarDays, Check, FileText, PenLine } from "lucide-react";
import type { ReactNode } from "react";

import { buttonClasses } from "@/components/ui/button-classes";
import { Chip } from "@/components/ui/chip";
import { TimelineItem } from "@/components/ui/timeline-item";
import { cn } from "@/lib/cn";

/*
  Small pictures of the app, drawn with its own parts so they follow the theme. What's in them
  is what the demo shows. Nothing in them can be clicked, and a screen reader hears the label.
*/

function Picture({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <div
      role="img"
      aria-label={label}
      className={cn(
        "cursor-default select-none rounded-xl bg-surface/60 p-4 text-sm leading-relaxed shadow-sm ring-1 ring-line sm:p-5",
        className,
      )}
    >
      {children}
    </div>
  );
}

function FakeButton({ children, secondary = false }: { children: ReactNode; secondary?: boolean }) {
  return <span className={buttonClasses(secondary ? "secondary" : "primary", "sm", "pointer-events-none")}>{children}</span>;
}

const JOBS = [
  { what: "Software Developer, Saunavuoro Oy", when: "Aug 2024 to now" },
  { what: "Teaching Assistant, Tampere University", when: "2023 to 2024" },
];
const SKILLS = ["Python", "FastAPI", "PostgreSQL", "Docker", "React", "7 more"];

export function ProfilePicture() {
  return (
    <Picture label="A CV that has been read: two jobs, twelve skills and two languages." className="space-y-4">
      <p className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <span className="flex items-center gap-2 font-medium">
          <FileText className="size-4 shrink-0 text-fg-muted" />
          mira-lind-cv.pdf
        </span>
        <span className="shrink-0 text-xs text-fg-muted">Read, and yours to correct</span>
      </p>
      <ul className="space-y-1.5 border-t border-line pt-4">
        {JOBS.map(({ what, when }) => (
          <li key={what} className="flex flex-wrap items-baseline justify-between gap-x-4">
            <span>{what}</span>
            <span className="text-xs text-fg-muted">{when}</span>
          </li>
        ))}
      </ul>
      <ul className="flex flex-wrap gap-1.5">
        {SKILLS.map((skill) => (
          <li key={skill}><Chip>{skill}</Chip></li>
        ))}
      </ul>
      <p className="text-xs text-fg-muted">English C1, Finnish A2</p>
    </Picture>
  );
}

const STEPS = [
  { title: "Looked for backend jobs in Tampere and Helsinki", said: "17 jobs, 6 strong and 7 possible", time: "1.3 s" },
  { title: "Read 6 ads", said: "To see what each one asks for", time: "2.1 s" },
];

export function AgentPicture() {
  return (
    <Picture
      label="The agent at work: it looked for backend jobs, read six ads, and asks whether it may save four of them."
      className="space-y-5"
    >
      <p className="font-semibold leading-snug">Find backend jobs in Tampere or Helsinki that don&apos;t need Finnish</p>
      <ol>
        {STEPS.map(({ title, said, time }) => (
          <TimelineItem key={title} dot="done" last={false}>
            <p className="flex items-baseline justify-between gap-4 font-medium leading-snug">
              {title}
              <span className="shrink-0 font-mono text-xs font-normal text-fg-muted">{time}</span>
            </p>
            <p className="text-fg-muted">{said}</p>
          </TimelineItem>
        ))}
        <TimelineItem dot="waiting" last>
          <p className="font-medium leading-snug">Save 4 jobs</p>
          <p className="text-fg-muted">Waiting for your answer</p>
          <p className="mt-3 flex flex-wrap gap-2">
            <FakeButton>Save all 4</FakeButton>
            <FakeButton secondary>Don&apos;t save any</FakeButton>
          </p>
        </TimelineItem>
      </ol>
    </Picture>
  );
}

const PARTS = [
  { part: "Skills", points: 26, weight: 35, text: "You meet 5 of its 6 skill requirements." },
  { part: "Experience", points: 20, weight: 20, text: "It asks for 2 years, and you have 2.5 years." },
  { part: "Languages", points: 15, weight: 15, text: "It needs English, and your level is C1." },
];

export function ScorePicture() {
  return (
    <Picture
      label="Parts of a score: skills 26 of 35 points, experience 20 of 20 and languages 15 of 15, each with the reason."
      className="space-y-4"
    >
      {PARTS.map(({ part, points, weight, text }) => (
        <div key={part} className="space-y-1.5">
          <p className="flex items-baseline justify-between gap-3">
            <span className="font-medium">{part}</span>
            <span className="text-xs tabular-nums text-fg-muted">
              <span className="text-sm text-fg">{points}</span> of {weight}
            </span>
          </p>
          <div className="h-1 overflow-hidden rounded-full bg-line">
            <div className="h-full rounded-full bg-fg/70" style={{ width: `${Math.round((points / weight) * 100)}%` }} />
          </div>
          <p className="text-xs text-fg-muted">{text}</p>
        </div>
      ))}
    </Picture>
  );
}

export function LetterPicture() {
  return (
    <Picture
      label="A cover letter with one sentence underlined, because the profile doesn't say it. It asks whether that's true."
      className="space-y-4"
    >
      <p>
        Our search for free times used to take 2 s. With a better index it takes 300 ms.{" "}
        <span className="rounded-sm bg-hue/15 box-decoration-clone underline decoration-hue decoration-2 underline-offset-[0.3em]">
          I&apos;ve led a team of five developers.
        </span>
      </p>
      <div className="space-y-3 rounded-lg bg-fill p-4 ring-1 ring-line">
        <div className="space-y-1">
          <p className="font-semibold leading-snug">Is this true?</p>
          <p className="text-fg-muted">Your profile doesn&apos;t say you led or managed this.</p>
        </div>
        <p className="flex flex-wrap gap-2">
          <FakeButton>Yes, it&apos;s true</FakeButton>
          <FakeButton secondary>Take it out</FakeButton>
        </p>
      </div>
    </Picture>
  );
}

const COLUMNS = [
  { stage: "Applied", company: "Tuulikello Energy", said: "Applied 4 days ago" },
  { stage: "Interview", company: "Pikkulokki Logistics", said: "Friday, 13:00", planned: true },
  { stage: "Offer", company: "Kelopuu Health", said: "Tell them by Monday", planned: true },
];

export function BoardPicture() {
  return (
    <Picture
      label="A board with applications under applied, interview and offer. Above it, a reminder that one employer hasn't answered for 16 days."
      className="space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-lg bg-fill p-4 ring-1 ring-line">
        <div className="space-y-0.5">
          <p className="font-medium leading-snug">No answer yet from Suopursu Systems</p>
          <p className="text-xs text-fg-muted">You applied for Backend Engineer 16 days ago.</p>
        </div>
        <FakeButton secondary>Write a follow-up</FakeButton>
      </div>
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
        {COLUMNS.map(({ stage, company, said, planned }) => (
          <div key={stage} className={cn("space-y-2", stage === "Applied" && "max-sm:hidden")}>
            <p className="px-0.5 text-xs font-medium">{stage}</p>
            <div className="h-20 space-y-1 rounded-lg bg-fill p-2.5 text-xs leading-snug ring-1 ring-line">
              <p className="font-semibold">{company}</p>
              <p className={cn("flex items-start gap-1", planned ? "text-fg" : "text-fg-muted")}>
                {planned ? <CalendarDays className="mt-px size-3 shrink-0" /> : null}
                {said}
              </p>
            </div>
          </div>
        ))}
      </div>
    </Picture>
  );
}

const REMARKS = [
  { icon: Check, tone: "text-success", title: "What works", said: "The search took two seconds, and now it takes a third of one." },
  { icon: PenLine, tone: "text-accent-text", title: "What to change", said: "Say first how you found out what was slow." },
];

export function InterviewPicture() {
  return (
    <Picture
      label="A question for an interview, with what on the profile answers it, and two remarks on an answer that was practised."
      className="space-y-4"
    >
      <p className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-xs text-fg-muted">
        <span>Technical interview, Pikkulokki Logistics</span>
        <span className="font-mono">3 of 5</span>
      </p>
      <p className="text-base font-semibold leading-snug">
        We need the map that dispatchers look at all day to be faster. What have you done that comes closest?
      </p>
      <div className="border-l-2 border-line pl-4">
        <p className="text-xs text-fg-muted">What you&apos;ve done</p>
        <p>Cut the search for free times from 2 s to 300 ms with a better index.</p>
      </div>
      <ul className="space-y-3 rounded-lg bg-fill p-4 ring-1 ring-line">
        {REMARKS.map(({ icon: Icon, tone, title, said }) => (
          <li key={title} className="flex gap-3">
            <Icon className={cn("mt-1 size-4 shrink-0", tone)} />
            <span>
              <span className="block font-medium">{title}</span>
              <span className="block text-fg-muted">{said}</span>
            </span>
          </li>
        ))}
      </ul>
    </Picture>
  );
}
