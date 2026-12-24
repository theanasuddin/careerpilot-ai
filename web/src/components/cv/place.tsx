"use client";

import { createContext, useContext, useEffect, useRef, type ReactNode, type RefObject } from "react";

import type { CvChange } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { goTo } from "@/lib/go-to";

type Place = {
  applicationId: string;
  /** What they wrote their CV in, so that it's read out in that language. */
  written: string;
  changes: Map<string, CvChange>;
  /** While someone looks for changes, nothing on it can be decided. */
  locked: boolean;
  /** The spot that had the keyboard last. */
  last: RefObject<Element | null>;
  /** What someone has just put on the CV, by its key. */
  arriving: string | null;
};

export const PlaceContext = createContext<Place | null>(null);

/** What every part of a CV needs to know about the whole. */
export function usePlace(): Place {
  const place = useContext(PlaceContext);
  if (!place) throw new Error("usePlace needs a CvSheet around it.");
  return place;
}

/** Keeps track of the spot that has the keyboard. */
export function useLastSpot(): RefObject<Element | null> {
  const last = useRef<Element | null>(null);
  useEffect(() => {
    const onFocus = ({ target }: FocusEvent) => {
      last.current = target instanceof Element ? target.closest("[data-spot]") : null;
    };
    document.addEventListener("focusin", onFocus);
    return () => document.removeEventListener("focusin", onFocus);
  }, []);
  return last;
}

/**
 * Something on the CV that can change. The button someone pressed is often gone after that, and
 * the keyboard would start from the top of the page again. So it stays at the spot.
 */
export function Spot({
  entry,
  className,
  children,
}: {
  /** The key of what stands here. The page goes to where something new has its place. */
  entry?: string;
  className?: string;
  children: ReactNode;
}) {
  const { last, arriving } = usePlace();
  const ref = useRef<HTMLDivElement>(null);
  const isNew = entry !== undefined && entry === arriving;
  useEffect(() => {
    if (last.current === ref.current && document.activeElement === document.body) {
      ref.current?.focus({ preventScroll: true });
    }
  });
  useEffect(() => {
    if (isNew) goTo(ref.current);
  }, [isNew]);
  return (
    <div ref={ref} data-spot tabIndex={-1} className={cn("outline-none", className)}>
      {children}
    </div>
  );
}
