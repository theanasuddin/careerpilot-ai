"use client";

import { useRef, useState } from "react";

import { useOnLeave } from "@/components/ui/use-on-leave";

/** As long as anyone listens. */
export const MOST_SECONDS = 180;
/** Someone who has said nothing for so long may have the wrong microphone. */
const QUIET_FOR = 4;
const QUIET = 0.02;

// Chrome and Firefox make the first one, Safari the second.
const TYPES = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];

export type Recorded = { recording: Blob; seconds: number };
export type RecorderTrouble = "denied" | "no_microphone" | "unsupported";

export const canRecord = () => typeof MediaRecorder !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia);

/** How loud it is right now, from 0 to 1. */
function loudness(analyser: AnalyserNode, samples: Uint8Array<ArrayBuffer>): number {
  analyser.getByteTimeDomainData(samples);
  const sum = samples.reduce((total, sample) => total + ((sample - 128) / 128) ** 2, 0);
  return Math.min(1, Math.sqrt(sum / samples.length) * 4);
}

/**
 * Records an answer. The microphone is on from `start` until `stop`, `forget`, three minutes, or
 * leaving the page, and at no other time. `meter` goes on an element, which gets the loudness as
 * `--level` while someone speaks.
 */
export function useRecorder(onDone: (recorded: Recorded) => void) {
  const [state, setState] = useState<"off" | "asking" | "on">("off");
  const [seconds, setSeconds] = useState(0);
  const [quiet, setQuiet] = useState(false);
  const [trouble, setTrouble] = useState<RecorderTrouble | null>(null);
  const meter = useRef<HTMLDivElement>(null);
  /** Switches everything off. With `true`, what was said so far is handed on. */
  const end = useRef<((keep: boolean) => void) | null>(null);
  const asked = useRef(0);

  async function start() {
    if (state !== "off") return;
    setTrouble(null);
    setSeconds(0);
    setQuiet(false);
    if (!canRecord()) return setTrouble("unsupported");
    setState("asking");
    const turn = ++asked.current;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
    } catch (error) {
      if (turn !== asked.current) return;
      setState("off");
      const none = error instanceof DOMException && error.name === "NotFoundError";
      return setTrouble(none ? "no_microphone" : "denied");
    }
    // They've left the page while the browser asked.
    if (turn !== asked.current) return stream.getTracks().forEach((track) => track.stop());
    record(stream);
  }

  function record(stream: MediaStream) {
    const mimeType = TYPES.find((type) => MediaRecorder.isTypeSupported(type));
    const recorder = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 32_000 });
    const parts: Blob[] = [];
    const audio = new AudioContext();
    const analyser = audio.createAnalyser();
    analyser.fftSize = 512;
    const samples = new Uint8Array(analyser.fftSize);
    audio.createMediaStreamSource(stream).connect(analyser);
    // Safari begins with it paused, and then it hears nothing.
    void audio.resume();
    const began = performance.now();
    const since = () => (performance.now() - began) / 1000;
    let heard = false;
    let keeps = true;

    const clock = window.setInterval(() => {
      const level = loudness(analyser, samples);
      heard ||= level > QUIET;
      meter.current?.style.setProperty("--level", level.toFixed(2));
      const now = since();
      setSeconds(Math.floor(now));
      setQuiet(!heard && now > QUIET_FOR && audio.state === "running");
      if (now >= MOST_SECONDS) end.current?.(true);
    }, 100);

    end.current = (keep) => {
      end.current = null;
      keeps = keep;
      window.clearInterval(clock);
      const took = Math.max(1, Math.round(since()));
      recorder.onstop = () => {
        for (const track of stream.getTracks()) track.stop();
        void audio.close();
        if (keeps && parts.length) onDone({ recording: new Blob(parts, { type: recorder.mimeType }), seconds: took });
      };
      recorder.stop();
      setState("off");
    };
    recorder.ondataavailable = ({ data }) => void (data.size && parts.push(data));
    // Someone has pulled out the headset.
    recorder.onerror = () => end.current?.(true);
    recorder.start(1_000);
    setState("on");
  }

  function forget() {
    asked.current += 1;
    end.current?.(false);
    setState("off");
  }
  useOnLeave(forget);

  return { state, seconds, quiet, trouble, meter, start, stop: () => end.current?.(true), forget };
}
