"use client";

import { useLayoutEffect, useRef, useState } from "react";

import { HairlineFrame } from "@/components/ui/hairline-frame";
import { cn } from "@/lib/cn";
import { clock, type FilmLine } from "@/lib/film";

const lessMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * The film, and below it what it says. It starts by itself, because whoever opens its page came
 * for it. For someone who asked their system for less motion it waits.
 */
export function Film({ lines }: { lines: FilmLine[] }) {
  const film = useRef<HTMLVideoElement>(null);
  const running = useRef<boolean | null>(null);
  const [current, setCurrent] = useState(-1);

  // Next keeps a page for a while after you've left it, and a hidden film would play on.
  useLayoutEffect(() => {
    const video = film.current;
    if (!video) return;
    running.current ??= !lessMotion();
    // It has no sound, but browsers only start a film by itself when it's muted as well.
    video.muted = true;
    if (running.current) video.play().catch(() => undefined);
    return () => {
      running.current = !video.paused;
      video.pause();
    };
  }, []);

  function goTo(second: number) {
    const video = film.current;
    if (!video) return;
    video.currentTime = second;
    video.play().catch(() => undefined);
    video.scrollIntoView({ block: "nearest", behavior: lessMotion() ? "auto" : "smooth" });
  }

  return (
    <>
      <div className="relative">
        <HairlineFrame />
        <video
          ref={film}
          controls
          playsInline
          preload="metadata"
          poster="/film/careerpilot.webp"
          width={1920}
          height={1080}
          aria-label="The film. What it says stands below it."
          onTimeUpdate={({ currentTarget: { currentTime } }) =>
            setCurrent(lines.findIndex(({ from, to }) => currentTime >= from && currentTime < to))
          }
          className="aspect-video h-auto w-full scroll-my-6 rounded-xl bg-[#0f0f0f] shadow-sm ring-1 ring-line"
        >
          <source src="/film/careerpilot.mp4" type="video/mp4" />
          <track kind="captions" src="/film/careerpilot.vtt" srcLang="en" label="English" />
        </video>
      </div>

      <section aria-labelledby="film-lines" className="space-y-4">
        <div className="space-y-1">
          <h2 id="film-lines" className="text-xl font-semibold tracking-tight">
            What it shows
          </h2>
          <p className="text-sm text-fg-muted">Press a line to go there.</p>
        </div>
        <ol className="gap-x-8 md:columns-2">
          {lines.map(({ from, text }, index) => (
            <li key={from} className="break-inside-avoid">
              <button
                type="button"
                onClick={() => goTo(from)}
                aria-current={index === current ? "true" : undefined}
                className={cn(
                  "relative flex w-full items-baseline gap-4 rounded-md px-4 py-2 text-left text-sm leading-relaxed transition-colors hover:bg-surface hover:text-fg",
                  index === current
                    ? "text-fg before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-hue"
                    : "text-fg-muted",
                )}
              >
                <span className="w-8 shrink-0 font-mono text-xs">{clock(from)}</span>
                <span>{text}</span>
              </button>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}
