"use client";

import { X } from "lucide-react";
import { useId, useRef, useState, type CSSProperties, type PointerEvent, type RefObject } from "react";

import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import { useAttachmentPage } from "@/lib/api/attachments";
import type { AttachmentDetail, Spot } from "@/lib/api/client";
import { boxBetween, moved, SHOWS, type Point } from "@/lib/attachments";
import { cn } from "@/lib/cn";

import type { Bars } from "./use-bars";

/** So many pages at first. Nobody reads a whole thesis here. */
const AT_FIRST = 3;
const MORE = 10;

const place = ({ left, top, right, bottom }: Spot): CSSProperties => ({
  left: `${left * 100}%`,
  top: `${top * 100}%`,
  width: `${(right - left) * 100}%`,
  height: `${(bottom - top) * 100}%`,
});

/** A black bar. The arrow keys move it, and a small button beside it takes it away. */
function Bar({
  spot,
  number,
  help,
  onMove,
  onRemove,
}: {
  spot: Spot;
  number: number;
  help: string;
  onMove: (spot: Spot) => void;
  onRemove: () => void;
}) {
  const name = `Bar ${number} on page ${spot.page + 1}, over ${spot.kind ? SHOWS[spot.kind] : "a place you picked"}`;
  // At the right edge there's no room beside it.
  const inside = spot.right > 0.93;
  return (
    <div className="absolute" style={place(spot)} onPointerDown={(event) => event.stopPropagation()}>
      <button
        type="button"
        aria-label={name}
        aria-describedby={help}
        data-bar
        onKeyDown={(event) => {
          if (event.key === "Delete" || event.key === "Backspace") {
            event.preventDefault();
            onRemove();
            return;
          }
          const next = moved(spot, event.key, event.shiftKey);
          if (!next) return;
          event.preventDefault();
          onMove(next);
        }}
        className="absolute inset-0 cursor-default bg-black focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-hue"
      />
      <button
        type="button"
        onClick={onRemove}
        aria-label={`Take away: ${name}`}
        className={cn(
          "absolute top-1/2 grid size-5 -translate-y-1/2 place-items-center rounded-full bg-fill text-fg shadow-md ring-1 ring-line hover:bg-accent-fill hover:text-white",
          inside ? "right-0.5" : "left-[calc(100%+0.25rem)]",
        )}
      >
        <X className="size-3" aria-hidden="true" />
      </button>
    </div>
  );
}

function Page({
  attachment,
  number,
  bars: { bars, change, open },
  drawing,
  help,
}: {
  attachment: AttachmentDetail;
  number: number;
  bars: Bars;
  drawing: boolean;
  help: string;
}) {
  const { data: picture, error, refetch } = useAttachmentPage(attachment.id, number);
  const [from, setFrom] = useState<Point | null>(null);
  const [box, setBox] = useState<Spot | null>(null);
  const sheet = useRef<HTMLElement>(null);

  const at = (event: PointerEvent<HTMLElement>): Point => {
    const { left, top, width, height } = event.currentTarget.getBoundingClientRect();
    return { x: (event.clientX - left) / width, y: (event.clientY - top) / height };
  };

  function stop() {
    setFrom(null);
    setBox(null);
  }

  /** The keyboard goes on from the bar that takes its place, or from the page. */
  function takeAway(spot: Spot) {
    const place = bars.filter(({ page }) => page === number).indexOf(spot);
    change(bars.filter((each) => each !== spot));
    requestAnimationFrame(() => {
      const left = [...(sheet.current?.querySelectorAll<HTMLElement>("[data-bar]") ?? [])];
      (left[place] ?? left.at(-1) ?? sheet.current)?.focus({ preventScroll: true });
    });
  }

  if (error && !picture) {
    return (
      <div className="space-y-3 rounded-lg p-4 ring-1 ring-line">
        <Problem error={error} />
        <Button size="sm" variant="secondary" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  return (
    <figure
      ref={sheet}
      tabIndex={-1}
      className={cn(
        "relative overflow-clip rounded-md bg-white shadow-lg outline-none ring-1 ring-line",
        // As high as a sheet of paper, until the picture is there.
        !picture && "aspect-[1/1.414] animate-pulse opacity-20",
        drawing && picture && "cursor-crosshair touch-none select-none",
      )}
      onPointerDown={(event) => {
        if (!drawing || !picture || event.button) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        setFrom(at(event));
      }}
      onPointerMove={(event) => {
        if (from) setBox(boxBetween(number, from, at(event)));
      }}
      onPointerUp={() => {
        if (box) change([...bars, box]);
        stop();
      }}
      onPointerCancel={stop}
    >
      {picture ? (
        // eslint-disable-next-line @next/next/no-img-element -- It's a data URL of their own file, made for this size.
        <img
          src={picture}
          alt={`Page ${number + 1} of ${attachment.label}`}
          draggable={false}
          className="block h-auto w-full"
        />
      ) : null}
      {picture
        ? open
            .filter(({ page }) => page === number)
            .map((spot, index) => (
              <span
                key={index}
                aria-hidden="true"
                style={place(spot)}
                className="absolute -m-0.5 box-content rounded-sm border-2 border-amber-500 bg-amber-400/20"
              />
            ))
        : null}
      {picture
        ? bars.map((spot, index) =>
            spot.page === number ? (
              <Bar
                key={index}
                spot={spot}
                number={index + 1}
                help={help}
                onMove={(next) => change(bars.with(index, next), { later: true })}
                onRemove={() => takeAway(spot)}
              />
            ) : null,
          )
        : null}
      {box ? <span aria-hidden="true" style={place(box)} className="absolute bg-black/70" /> : null}
    </figure>
  );
}

/** Its pages, with a bar over each place that nobody needs to see. */
export function PagesCard({
  ref,
  attachment,
  bars,
  drawing,
}: {
  ref?: RefObject<HTMLElement | null>;
  attachment: AttachmentDetail;
  bars: Bars;
  drawing: boolean;
}) {
  const help = useId();
  const [shown, setShown] = useState(AT_FIRST);
  const more = Math.min(MORE, attachment.pages - shown);
  return (
    <section ref={ref} aria-label="Its pages" className="scroll-mt-24 space-y-4">
      <p id={help} hidden>
        The arrow keys move it, with Shift they change its size, and Delete takes it away.
      </p>
      {Array.from({ length: Math.min(shown, attachment.pages) }, (_, number) => (
        <div key={number} className="space-y-1.5">
          <Page attachment={attachment} number={number} bars={bars} drawing={drawing} help={help} />
          {attachment.pages > 1 || drawing ? (
            <div className="flex items-center justify-between gap-4 text-xs text-fg-muted">
              <span>
                Page {number + 1} of {attachment.pages}
              </span>
              {drawing ? (
                // For the keyboard: in the middle of the page, from where the arrows move it.
                <button
                  type="button"
                  className="font-medium text-accent-text underline-offset-4 hover:underline"
                  onClick={() =>
                    bars.change([
                      ...bars.bars,
                      { page: number, left: 0.4, top: 0.48, right: 0.6, bottom: 0.52, kind: null },
                    ])
                  }
                >
                  Put a bar on this page
                </button>
              ) : null}
            </div>
          ) : null}
        </div>
      ))}
      {more > 0 ? (
        <Button variant="secondary" onClick={() => setShown(shown + more)}>
          {more === 1 ? "Show the last page" : `Show ${more} more pages`}
        </Button>
      ) : null}
    </section>
  );
}
