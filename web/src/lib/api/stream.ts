/** The API says something at least every 15 seconds, if only to keep the connection open. */
const TOO_QUIET = 40_000;

/**
 * The JSON of each event in a stream of server-sent events, as it comes in. The browser's own
 * EventSource can only GET and sends no access token, so this reads the answer to a fetch.
 *
 * Throws when the connection breaks. A phone that slept for a while often has one that's broken
 * without saying so, which is why silence counts too.
 */
export async function* readEvents<T>(stream: ReadableStream<Uint8Array>): AsyncGenerator<T, void> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let rest = "";
  try {
    while (true) {
      const { done, value } = await beforeItsTooQuiet(reader.read());
      if (done) return;
      rest += decoder.decode(value, { stream: true });
      const events = rest.split("\n\n");
      rest = events.pop() ?? "";
      for (const event of events) {
        const data = event
          .split("\n")
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice("data:".length));
        if (data.length) yield JSON.parse(data.join("\n")) as T;
      }
    }
  } finally {
    void reader.cancel().catch(() => {});
  }
}

async function beforeItsTooQuiet<T>(answer: Promise<T>): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const silence = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error("The stream went quiet")), TOO_QUIET);
  });
  try {
    return await Promise.race([answer, silence]);
  } finally {
    clearTimeout(timer);
  }
}
