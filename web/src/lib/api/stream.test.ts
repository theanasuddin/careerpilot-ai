import { afterEach, describe, expect, it, vi } from "vitest";

import { readEvents } from "./stream";

/** A stream that sends these pieces and then ends, breaks or stays open. */
function streamOf(pieces: (string | Uint8Array)[], end: "done" | "broken" | "silent" = "done") {
  const encoder = new TextEncoder();
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const piece of pieces) controller.enqueue(typeof piece === "string" ? encoder.encode(piece) : piece);
      if (end === "done") controller.close();
    },
    pull(controller) {
      if (end === "broken") controller.error(new TypeError("network error"));
      return new Promise(() => {});
    },
  });
}

async function all(stream: ReadableStream<Uint8Array>): Promise<unknown[]> {
  const events: unknown[] = [];
  for await (const event of readEvents(stream)) events.push(event);
  return events;
}

afterEach(() => void vi.useRealTimers());

describe("readEvents", () => {
  it("reads events however they're cut up on the way", async () => {
    const word = new TextEncoder().encode('data: {"word":"Mäntsälä"}\n\n');
    const stream = streamOf([
      'data: {"step":1}\n\ndata: {"st',
      'ep":2}\n',
      "\n",
      // In the middle of an ä.
      word.slice(0, 17),
      word.slice(17),
    ]);
    expect(await all(stream)).toEqual([{ step: 1 }, { step: 2 }, { word: "Mäntsälä" }]);
  });

  it("skips what only keeps the connection open", async () => {
    const stream = streamOf([": ping\n\n", 'id: 7\nevent: run\ndata: {"step":1}\n\n', ": ping\n\n"]);
    expect(await all(stream)).toEqual([{ step: 1 }]);
  });

  it("says so when the connection breaks, after the events that came through", async () => {
    const events = readEvents(streamOf(['data: {"step":1}\n\n'], "broken"));
    expect((await events.next()).value).toEqual({ step: 1 });
    await expect(events.next()).rejects.toThrow("network error");
  });

  it("gives up on a connection that has gone silent", async () => {
    vi.useFakeTimers();
    const events = readEvents(streamOf(['data: {"step":1}\n\n'], "silent"));
    expect((await events.next()).value).toEqual({ step: 1 });
    const next = expect(events.next()).rejects.toThrow("quiet");
    await vi.advanceTimersByTimeAsync(40_000);
    await next;
  });
});
