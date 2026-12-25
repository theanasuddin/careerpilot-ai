"use client";

import { CircleStop, Headphones, LoaderCircle, Mic, RotateCcw } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode, type Ref } from "react";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/field";
import { PulseDot } from "@/components/ui/pulse-dot";
import { cn } from "@/lib/cn";
import { timerLabel } from "@/lib/interviews";
import { LANGUAGE_OPTIONS } from "@/lib/languages";

import { MOST_SECONDS, useRecorder, type Recorded, type RecorderTrouble } from "./use-recorder";

const TROUBLE: Record<RecorderTrouble, string> = {
  denied:
    "Your browser didn't let us use the microphone. Allow it beside the address of this page, or type your answer.",
  no_microphone: "Your browser found no microphone. Plug one in, or type your answer.",
  unsupported: "This browser can't record. Type your answer, or try another browser.",
};

// How far each bar goes along with the voice.
const BARS = [0.35, 0.6, 0.85, 1, 0.75, 0.95, 0.55, 0.8, 0.4];

/** Moves with the voice, so people see that they're heard. */
function Meter({ ref }: { ref: Ref<HTMLDivElement> }) {
  return (
    <div ref={ref} className="flex h-10 items-center gap-1" aria-hidden="true">
      {BARS.map((reach, index) => (
        <span
          key={index}
          className="h-full w-1 rounded-full bg-hue transition-transform duration-100 ease-linear"
          style={{ transform: `scaleY(calc(0.12 + var(--level, 0) * ${reach}))` }}
        />
      ))}
    </div>
  );
}

/** Says an answer out loud. `onSaid` gets the recording, and the words come back from the model. */
export function SayIt({
  writing,
  language,
  onLanguage,
  onSaid,
}: {
  /** The last recording is being written down. */
  writing: boolean;
  language: string;
  onLanguage: (language: string) => void;
  onSaid: (recorded: Recorded) => void;
}) {
  const id = useId();
  const { state, seconds, quiet, trouble, meter, start, stop, forget } = useRecorder(onSaid);
  const on = state === "on";
  const left = MOST_SECONDS - seconds;

  if (writing) {
    return (
      <p role="status" className="flex items-start gap-2 py-6 text-sm text-fg-muted">
        <PulseDot className="relative mt-1.5 size-2" />
        Writing down what you said.
      </p>
    );
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        {on ? (
          <>
            <Button onClick={stop}>
              <CircleStop aria-hidden="true" />
              I&apos;m done
            </Button>
            <Meter ref={meter} />
            <p className={cn("font-mono text-sm tabular-nums", left <= 20 ? "text-warning" : "text-fg")} role="timer">
              {timerLabel(seconds)}
              {left <= 20 ? <span className="font-sans"> ({left} seconds left)</span> : null}
            </p>
            <Button variant="ghost" onClick={forget}>
              <RotateCcw aria-hidden="true" />
              Start over
            </Button>
          </>
        ) : (
          <>
            <Button disabled={state === "asking"} onClick={() => void start()}>
              {state === "asking" ? (
                <LoaderCircle className="animate-spin" aria-hidden="true" />
              ) : (
                <Mic aria-hidden="true" />
              )}
              Start speaking
            </Button>
            <label htmlFor={id} className="flex items-center gap-2 text-sm text-fg-muted">
              in
              <Select id={id} value={language} className="w-auto!" onChange={(event) => onLanguage(event.target.value)}>
                {LANGUAGE_OPTIONS.map(({ code, name }) => (
                  <option key={code} value={code}>
                    {name}
                  </option>
                ))}
              </Select>
            </label>
          </>
        )}
      </div>
      <p role="status" className="text-xs leading-relaxed text-fg-muted">
        {quiet
          ? "We don't hear anything yet. Is it the right microphone?"
          : on
            ? "One to two minutes are enough."
            : state === "asking"
              ? "Your browser asks whether you allow the microphone."
              : "A model writes down what you say, and you can put it right before it counts. The recording isn't kept."}
      </p>
      {trouble ? (
        <p role="alert" className="text-sm text-warning">
          {TROUBLE[trouble]}
        </p>
      ) : null}
    </div>
  );
}

/** Plays back what someone has just said. It never leaves their browser for this. */
export function ListenBack({ recording, children }: { recording: Blob; children: ReactNode }) {
  const player = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const audio = player.current!;
    const url = URL.createObjectURL(recording);
    audio.src = url;
    return () => {
      audio.pause();
      URL.revokeObjectURL(url);
    };
  }, [recording]);

  function toggle() {
    const audio = player.current!;
    if (playing) audio.pause();
    else {
      audio.currentTime = 0;
      void audio.play();
    }
  }

  return (
    <>
      <audio ref={player} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} />
      <Button size="sm" variant="ghost" aria-pressed={playing} onClick={toggle}>
        <Headphones aria-hidden="true" />
        {playing ? "Stop" : children}
      </Button>
    </>
  );
}
