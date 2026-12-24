"use client";

import { useEffect, useEffectEvent, useRef } from "react";

import type { Run } from "@/lib/api/client";

/**
 * While the agent works, its newest step stays in view, and so does the answer in the end.
 * Someone who scrolls up to read is left alone until they're back at the end of the steps.
 */
export function useFollow(run: Run, newest: () => Element | null | undefined): void {
  const working = run.status === "working";
  const wasWorking = useRef(working);
  const following = useRef(true);
  const step = run.steps.at(-1);

  const endInView = useEffectEvent(() => {
    const end = newest()?.getBoundingClientRect().bottom;
    return end !== undefined && end <= window.innerHeight;
  });
  const follow = useEffectEvent(() => {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    newest()?.scrollIntoView({ block: "nearest", behavior: still ? "auto" : "smooth" });
  });

  useEffect(() => {
    if (!working) return;
    let before = window.scrollY;
    const onScroll = () => {
      // Our own scrolling only ever goes down.
      if (window.scrollY < before) following.current = false;
      before = window.scrollY;
      if (endInView()) following.current = true;
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [working]);

  // A letter's step has one more line with each part of the work.
  const state = [run.status, run.steps.length, step?.status, step?.found?.length].join();
  useEffect(() => {
    const live = working || wasWorking.current;
    wasWorking.current = working;
    if (live && following.current) follow();
  }, [working, state]);
}
