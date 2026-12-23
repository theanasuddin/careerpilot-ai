import Link from "next/link";

import type { Market, Progress } from "@/lib/api/client";
import { days } from "@/lib/insights";
import { filtersToSearch, NO_FILTERS } from "@/lib/jobs";

type TileProps = { label: string; value: number; note: string; href: string };

function Tile({ label, value, note, href }: TileProps) {
  return (
    <li className="bg-fill">
      <Link href={href} className="block h-full space-y-1.5 bg-surface/50 p-5 transition-colors hover:bg-surface">
        <span className="block text-sm text-fg-muted">{label}</span>
        <span className="block text-3xl font-semibold leading-none tracking-tight text-fg">
          {value.toLocaleString("en")}
        </span>
        <span className="block text-xs text-fg-muted">{note}</span>
      </Link>
    </li>
  );
}

function sentNote({ saved, applied, waiting }: Progress): string {
  if (!applied) return saved ? `${saved} saved so far` : "none saved yet";
  return waiting ? `${waiting} still waiting` : "none still waiting";
}

function answersNote({ applied, usual_days }: Progress): string {
  if (usual_days !== null) return `usually after ${days(usual_days)}`;
  return applied ? "nobody has answered yet" : "after your first application";
}

/** The four numbers that sum up a search. Each leads to what it counts. */
export function Tiles({ market, progress }: { market: Market | null; progress: Progress }) {
  return (
    <ul className="grid grid-cols-2 gap-px overflow-hidden rounded-xl bg-line ring-1 ring-line lg:grid-flow-col lg:auto-cols-fr lg:grid-cols-none">
      {market ? (
        <>
          <Tile
            label="Within your reach"
            value={market.jobs}
            note={`of ${market.open_jobs.toLocaleString("en")} open jobs`}
            href={`/jobs${filtersToSearch({ ...NO_FILTERS, within_reach: true })}`}
          />
          <Tile
            label="Strong matches"
            value={market.strong}
            note={`and ${market.possible.toLocaleString("en")} possible`}
            href={`/jobs${filtersToSearch({ ...NO_FILTERS, fit: ["strong"] })}`}
          />
        </>
      ) : null}
      <Tile label="Applications sent" value={progress.applied} note={sentNote(progress)} href="/applications" />
      <Tile label="Answers" value={progress.answered} note={answersNote(progress)} href="/applications" />
    </ul>
  );
}
