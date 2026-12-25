"use client";

import { ArrowLeft, ArrowRight, CircleAlert, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useEffectEvent, useId, useRef, useState, type ReactNode } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { addJobHref, isPicture, linkIn, siteOf, textOfAd, type Given } from "@/lib/adding";
import { useAddJob, useLook } from "@/lib/api/adding";
import { useAddToBoard } from "@/lib/api/applications";
import type { JobFactsInput, Look } from "@/lib/api/client";
import { arrivedWith, takeCarried, takeShared } from "@/lib/arrivals";
import { exampleAd } from "@/lib/example-ad";

import { JobBackLink } from "../back-link";
import { AdBox } from "./ad-box";
import { FoundAd } from "./found-ad";
import { Ways } from "./ways";

/** What takes a moment now, for someone who waits. */
function doing(given: Given): string {
  if (given.kind === "page") return `Reading the page of ${siteOf(given.url)}`;
  if (given.kind === "files") {
    if (!given.files.every(isPicture)) return `Reading ${given.files[0].name}`;
    return "A model is copying the words. This can take half a minute.";
  }
  const link = linkIn(given.text);
  return link ? `Opening ${siteOf(link)}` : "Reading the ad";
}

function sourceOf(given: Given | undefined, url: string | null): string {
  if (given?.kind === "files") {
    if (given.files.every(isPicture)) return given.files.length > 1 ? "From your pictures" : "From your picture";
    return `From ${given.files[0].name}`;
  }
  if (given?.kind === "text" && !linkIn(given.text)) return "From the text you gave us";
  return url ? `From ${siteOf(url)}` : "From the page you had open";
}

/** The ad is there, and only we can't read it. So its text can come another way. */
const TEXT_HELPS = new Set<Look["why"]>([
  "by_hand",
  "refused",
  "not_allowed",
  "empty",
  "wall",
  "unavailable",
  "too_slow",
  "too_long",
  "in_circles",
  "other",
]);

/** Adding a job from any ad: a box for a link, a text or a file, then what we found to check. */
export function AddJobView() {
  const params = useSearchParams();
  const router = useRouter();
  const inDemo = useInDemo();
  const toBoard = params.get("to") === "board";

  const look = useLook();
  const add = useAddJob();
  const save = useAddToBoard();
  const [draft, setDraft] = useState("");
  // Where the ad is, when we couldn't open it and its text has to come another way.
  const [link, setLink] = useState<string | null>(null);
  // A phone couldn't hand over what someone shared.
  const [lost, setLost] = useState(false);
  // The jobs on a page that has several. They stay while someone tries one after the other.
  const [list, setList] = useState<Look["jobs"]>([]);
  const [listedOn, setListedOn] = useState<string | null>(null);
  // A job that's in opens by itself.
  const [opening, setOpening] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  const given = look.variables;
  const { ad, why, said } = look.data ?? {};
  const url = look.data?.url ?? link;
  const working = look.isPending && given ? doing(given) : opening ? "It's in. Opening it" : null;

  function startAgain() {
    look.reset();
    add.reset();
    setDraft("");
    setLink(null);
    setLost(false);
    setList([]);
    setOpening(false);
  }
  useOnLeave(() => {
    if (opening) startAgain();
  });

  function open(jobId: number) {
    setOpening(true);
    const toTheJob = () => router.push(`/jobs/${jobId}`);
    if (!toBoard) return toTheJob();
    save.mutate(jobId, {
      onSuccess: ({ id }) => router.push(`/applications/${id}`),
      // The job is in, so its own page is the next best place. It can be saved from there.
      onError: toTheJob,
    });
  }

  /** `picked` when it's one of the jobs on the list, which stays then. */
  function give(next: Given, { picked = false } = {}) {
    setLost(false);
    if (!picked) {
      setList([]);
      setListedOn(null);
    }
    look.mutate(next, {
      onSuccess: (found) => {
        if (found.job && !found.ad) return open(found.job.id);
        if (found.jobs.length) {
          setList(found.jobs);
          setListedOn(found.url);
        }
        if (found.ad || !found.url || !TEXT_HELPS.has(found.why)) return;
        setLink(found.url);
        setDraft("");
      },
    });
  }

  async function addIt(facts: JobFactsInput) {
    if (!ad) return;
    const job = await add.mutateAsync({ ...facts, html: ad.html, published_on: ad.published_on });
    open(job.id);
  }

  function changeText() {
    if (!ad) return;
    // Its first lines may say what the job is, and they're on the form already.
    const above = [ad.title, ad.company, ad.location].filter(Boolean).join("\n");
    setDraft(`${above}\n\n${textOfAd(ad.html)}`.trim());
    setLink(url);
    look.reset();
  }

  // Something came along: from another page of ours, the bookmark button or another app.
  const receive = useEffectEvent(async () => {
    const arrival =
      takeCarried() ?? (params.has("shared") ? await takeShared() : arrivedWith(params, window.location.hash));
    if (!arrival) return;
    window.history.replaceState(null, "", addJobHref({ toBoard }));
    startAgain();
    setDraft(arrival.draft ?? "");
    setLink(arrival.link ?? null);
    setLost(arrival.lost ?? false);
    if (arrival.given) give(arrival.given);
  });
  useEffect(() => {
    const timer = setTimeout(() => void receive());
    return () => clearTimeout(timer);
  }, [params]);

  useEffect(() => {
    if (ad) heading.current?.focus();
    // On a phone the keyboard would cover what we have to say.
    else if (why && window.matchMedia("(pointer: fine)").matches) {
      box.current?.focus();
      // Whatever they paste next takes the place of what's there.
      box.current?.select();
    }
  }, [ad, why]);

  return (
    <div data-wide className="space-y-8">
      {toBoard ? (
        <Link
          href="/applications"
          className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
        >
          <ArrowLeft className="size-4" aria-hidden="true" />
          Back to your board
        </Link>
      ) : (
        <JobBackLink />
      )}
      <PageHeader
        title="Add a job"
        description={
          toBoard
            ? "For an ad you found yourself, or a job you've applied to already. You can say how far along you are once it's in."
            : "For an ad you found yourself, wherever it is. Landswell reads it, and you check what it found."
        }
      />

      {ad ? (
        <FoundAd
          key={look.submittedAt}
          ad={ad}
          url={url}
          source={sourceOf(given, url)}
          same={look.data?.job ?? null}
          copiedBy={look.data?.copied_by ?? null}
          pictures={given?.kind === "files" ? given.files.filter(isPicture) : []}
          toBoard={toBoard}
          onAdd={addIt}
          adding={opening}
          onChangeText={changeText}
          onBack={list.length ? () => look.reset() : startAgain}
          back={list.length ? "Back to the list" : "Start again"}
          heading={heading}
        />
      ) : (
        <div className="grid grid-cols-1 gap-x-12 gap-y-10 xl:grid-cols-[minmax(0,1fr)_20rem] xl:items-start">
          <div className="space-y-6">
            {why && said && !(why === "list" && list.length) ? (
              <Notice>
                {said}
                {/* This one says so itself. */}
                {TEXT_HELPS.has(why) && link && why !== "by_hand"
                  ? " Open the ad yourself, copy all of its text and paste it here."
                  : null}
              </Notice>
            ) : null}
            {lost ? (
              <Notice>
                What you shared didn&apos;t arrive, which can happen the first time. Add it here. From now on it comes
                along by itself.
              </Notice>
            ) : null}
            <AdBox
              ref={box}
              value={draft}
              onChange={setDraft}
              link={link}
              onForgetLink={() => setLink(null)}
              onGive={give}
              working={working !== null}
            >
              {inDemo ? (
                <Button
                  variant="ghost"
                  disabled={working !== null}
                  onClick={() => {
                    const text = exampleAd(new Date());
                    setDraft(text);
                    give({ kind: "text", text });
                  }}
                >
                  Use an example
                </Button>
              ) : null}
            </AdBox>
            <div role="status" className="flex items-center gap-3 text-sm text-fg-muted empty:hidden">
              {working ? (
                <>
                  <LoaderCircle className="size-4 shrink-0 animate-spin text-accent-text" aria-hidden="true" />
                  {working}
                  {look.isPending ? (
                    <Button variant="ghost" size="sm" onClick={() => look.reset()}>
                      Stop
                    </Button>
                  ) : null}
                </>
              ) : null}
            </div>
            <Problem error={look.error} />
            {list.length && !working ? (
              <PickOne jobs={list} onPick={(url) => give({ kind: "text", text: url, listedOn }, { picked: true })} />
            ) : null}
          </div>
          <Ways inDemo={inDemo} />
        </div>
      )}
    </div>
  );
}

function Notice({ children }: { children: ReactNode }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-xl bg-surface/50 p-4 ring-1 ring-line md:px-6">
      <CircleAlert className="mt-0.5 size-5 shrink-0 text-warning" aria-hidden="true" />
      <p className="text-sm leading-relaxed text-fg">{children}</p>
    </div>
  );
}

/** The jobs on a page that lists several, for someone who gave us its address. */
function PickOne({ jobs, onPick }: { jobs: Look["jobs"]; onPick: (url: string) => void }) {
  const id = useId();
  return (
    <Card aria-labelledby={id}>
      <CardHeader id={id} title="Which job do you mean?" description="That page lists several." />
      <ul className="-mx-2 max-h-[60dvh] divide-y divide-line overflow-y-auto [scrollbar-width:thin]">
        {jobs.map(({ title, url }) => (
          <li key={url}>
            <button
              type="button"
              onClick={() => onPick(url)}
              className="group flex w-full items-center justify-between gap-4 rounded-md px-2 py-2.5 text-left text-sm text-fg hover:bg-surface"
            >
              <span className="min-w-0 [overflow-wrap:anywhere]">{title}</span>
              <ArrowRight
                className="size-4 shrink-0 text-fg-muted transition-transform group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
