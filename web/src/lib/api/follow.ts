import { ApiError, NETWORK_ERROR_MESSAGE } from "./errors";
import { readEvents } from "./stream";

/** What this tab hears about as it happens. For the rest, pages ask every other second. */
const followed = new Set<string>();

export function isFollowed(id: string): boolean {
  return followed.has(id);
}

/**
 * Follows a stream of states to its end, and returns the first one. The rest comes in while
 * people look around in the app, because no page holds the stream.
 */
export async function follow<State>(
  answer: Promise<ReadableStream<Uint8Array> | null>,
  {
    idOf,
    onState,
    onEnd,
  }: {
    idOf: (state: State) => string;
    /** Called for the first state too. */
    onState: (state: State) => void;
    /** Called with the last state there was, which isn't the final one when the connection broke. */
    onEnd: (state: State) => void;
  },
): Promise<State> {
  const body = await answer;
  const events = body ? readEvents<State>(body) : undefined;
  const first = await events?.next().catch(() => undefined);
  if (!events || !first?.value) throw new ApiError(0, "network", NETWORK_ERROR_MESSAGE);
  let state: State = first.value;
  const id = idOf(state);
  followed.add(id);
  onState(state);
  void (async () => {
    try {
      for await (state of events) onState(state);
    } catch {
      // The connection is gone. The work goes on without it.
    }
    followed.delete(id);
    onEnd(state);
  })();
  return state;
}
