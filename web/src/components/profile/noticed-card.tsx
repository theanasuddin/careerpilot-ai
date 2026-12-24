"use client";

import { Check } from "lucide-react";
import { useRef, useState } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { countOf } from "@/lib/agent";
import type { Notice } from "@/lib/api/client";
import { useLeaveNotice, useNotices } from "@/lib/api/noticed";

/** So many at first. What matters most is among them. */
const SHOWN = 3;

const GUIDES = {
  aalto: "https://www.aalto.fi/en/student-guide/writing-a-cv",
  turku: "https://sites.utu.fi/rekry/en/cv/",
  tek: "https://www.tek.fi/sites/default/files/attachments/_tek-lehti_cv-havainnollistus_eng.pdf",
};

function Guide({ to, children }: { to: keyof typeof GUIDES; children: string }) {
  return (
    <a
      href={GUIDES[to]}
      target="_blank"
      rel="noopener noreferrer"
      className="text-fg underline decoration-line underline-offset-2 hover:decoration-hue"
    >
      {children}
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}

function Found({
  notice: { what, why, where, do: label },
  onGo,
  onLeave,
}: {
  notice: Notice;
  onGo: (where: string) => void;
  onLeave: () => void;
}) {
  const go = { size: "sm", variant: "secondary", "aria-label": `${label}: ${what}`, children: label } as const;
  return (
    <li className="space-y-3 py-4 first:pt-0 last:pb-0 [overflow-wrap:anywhere]">
      <div className="space-y-1">
        <h3 className="text-sm font-medium leading-snug text-fg">{what}</h3>
        <p className="text-xs leading-relaxed text-fg-muted">{why}</p>
      </div>
      <div className="flex flex-wrap items-center gap-1">
        {where === "design" ? <ButtonLink href="/documents/design#cv" {...go} /> : <Button onClick={() => onGo(where)} {...go} />}
        <Button size="sm" variant="ghost" onClick={onLeave} aria-label={`Leave it as it is: ${what}`}>
          Leave it as it is
        </Button>
      </div>
    </li>
  );
}

/** What someone who reads their CV would miss, or stumble over. Each of them leads to the place on
 * this page where that can change. */
export function NoticedCard({ onGo }: { onGo: (where: string) => void }) {
  const { data, error, refetch } = useNotices();
  const leave = useLeaveNotice();
  const [all, setAll] = useState(false);
  const [said, setSaid] = useState("");
  const title = useRef<HTMLHeadingElement>(null);

  if (!data && !error) return <Skeleton className="h-80 rounded-xl" />;
  const open = data?.notices.filter((notice) => !notice.left) ?? [];
  const left = data?.notices.filter((notice) => notice.left) ?? [];
  const others = open.length - SHOWN;

  function settle({ key }: Notice, as: boolean) {
    leave.mutate({ key, left: as });
    setSaid(as ? "Left as it is." : "Back on the list.");
    // Its button is gone, and the keyboard shouldn't have to start over.
    title.current?.focus();
  }

  return (
    <Card
      id="noticed"
      aria-labelledby="noticed-title"
      className="scroll-mt-24 xl:max-h-[calc(100dvh-4rem)] xl:overflow-y-auto xl:[scrollbar-width:thin]"
    >
      <header className="mb-5 space-y-1">
        <div className="flex items-start justify-between gap-4">
          <h2
            ref={title}
            id="noticed-title"
            tabIndex={-1}
            className="text-lg font-semibold leading-tight text-fg outline-none"
          >
            What people notice
          </h2>
          {open.length ? <Chip className="shrink-0">{countOf(open.length, "thing")}</Chip> : null}
        </div>
        <p className="text-sm text-fg-muted">What a recruiter would miss in your CV, or stumble over.</p>
      </header>
      {error && !data ? (
        <div className="space-y-3">
          <Problem error={error} />
          <Button size="sm" variant="secondary" onClick={() => void refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <div className="space-y-4">
          {open.length ? (
            <ul className="divide-y divide-line">
              {(all ? open : open.slice(0, SHOWN)).map((notice) => (
                <Found key={notice.key} notice={notice} onGo={onGo} onLeave={() => settle(notice, true)} />
              ))}
            </ul>
          ) : (
            <p className="flex items-center gap-1.5 text-sm text-fg">
              <Check className="size-4 shrink-0 text-success" aria-hidden="true" />
              Nothing stands out.
            </p>
          )}
          {others > 0 ? (
            <Button
              size="sm"
              variant="ghost"
              aria-expanded={all}
              onClick={() => setAll(!all)}
              className="-ml-3"
            >
              {all ? "Show fewer" : `Show the other ${others}`}
            </Button>
          ) : null}
          <Problem error={leave.error} />
          {left.length ? (
            <details className="group border-t border-line pt-4 text-xs">
              <summary className="w-fit cursor-pointer text-fg-muted hover:text-fg">
                {countOf(left.length, "thing")} you left as {left.length === 1 ? "it is" : "they are"}
              </summary>
              <ul className="mt-3 space-y-2">
                {left.map((notice) => (
                  <li key={notice.key} className="flex items-baseline justify-between gap-4 text-fg-muted">
                    <span className="min-w-0 [overflow-wrap:anywhere]">{notice.what}</span>
                    <button
                      type="button"
                      onClick={() => settle(notice, false)}
                      aria-label={`Bring it back: ${notice.what}`}
                      className="shrink-0 font-medium text-accent-text underline-offset-4 hover:underline"
                    >
                      Bring it back
                    </button>
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
          <p className="border-t border-line pt-4 text-xs leading-relaxed text-fg-muted">
            Most of this is in the CV guides of <Guide to="aalto">Aalto University</Guide>, the{" "}
            <Guide to="turku">University of Turku</Guide> and <Guide to="tek">TEK</Guide>, the engineers&apos; union.
          </p>
        </div>
      )}
      <p role="status" className="sr-only">
        {said}
      </p>
    </Card>
  );
}
