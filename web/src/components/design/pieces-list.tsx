import type { CvPiece } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { keysOf } from "@/lib/cv";
import { dateRange } from "@/lib/profile";

export type KeepOff = (piece: CvPiece, off: boolean) => void;

/** "2018 to 2021" is enough to see what's old. */
function yearsOf({ start_date, end_date, is_current }: CvPiece): string {
  return dateRange({ start_date: start_date?.slice(0, 4), end_date: end_date?.slice(0, 4), is_current });
}

/** The jobs, the projects or whatever else a part of the CV has, each with a tick when it's on it. */
export function PiecesList({
  id,
  name,
  pieces,
  keepOff,
}: {
  id: string;
  /** What the part is called. */
  name: string;
  pieces: CvPiece[];
  keepOff: KeepOff;
}) {
  const keys = keysOf(pieces.map(({ key }) => key));
  const isOwn = pieces.every(({ part }) => part === "own");
  return (
    <div id={id} role="group" aria-label={`What's on your CV: ${name}`} className="px-3 pb-3">
      <ul>
        {pieces.map((piece, index) => (
          <li key={keys[index]}>
            <label className="flex cursor-pointer items-start gap-2.5 py-1.5 leading-snug">
              <input
                type="checkbox"
                className="mt-0.5 size-4 shrink-0 accent-accent-fill"
                checked={piece.on_cv}
                onChange={({ target }) => keepOff(piece, !target.checked)}
              />
              <span
                className={cn(
                  "flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2 [overflow-wrap:anywhere]",
                  !piece.on_cv && "text-fg-muted",
                )}
              >
                {piece.name} <span className="text-xs text-fg-muted">{piece.about}</span>
              </span>{" "}
              <span className="shrink-0 text-xs leading-5 text-fg-muted">{yearsOf(piece)}</span>
            </label>
          </li>
        ))}
      </ul>
      <p className="mt-1.5 text-xs leading-relaxed text-fg-muted">
        What&apos;s off your CV stays on your profile{isOwn ? "." : ", and still counts for matches and letters."}
      </p>
    </div>
  );
}
