import type { BrowserOptions, ErrorEvent, NodeOptions } from "@sentry/nextjs";

/** What Sentry would add to an error by itself. */
const NOTHING: BrowserOptions["dataCollection"] = {
  userInfo: false,
  cookies: false,
  httpHeaders: { request: false, response: false },
  httpBodies: [],
  urlQueryParams: false,
  genAI: { inputs: false, outputs: false },
  graphQL: { document: false, variables: false },
  databaseQueryData: false,
  queues: false,
  stackFrameVariables: false,
};

/** The parts of Sentry that catch errors and make sense of them. The others write down clicks,
 * requests and visits. */
const PARTS = new Set([
  "EventFilters",
  // Knows the address of the page.
  "HttpContext",
  "GlobalHandlers",
  "OnUncaughtException",
  "OnUnhandledRejection",
  "LinkedErrors",
  "Dedupe",
  "NextjsClientStackFrameNormalization",
  "DistDirRewriteFrames",
]);

export const SENTRY_OPTIONS = {
  dsn: process.env.NEXT_PUBLIC_SENTRY_DSN,
  dataCollection: NOTHING,
  integrations: (all) => all.filter(({ name }) => PARTS.has(name)),
  sendClientReports: false,
  beforeSend: onlyWhatHelps,
} satisfies BrowserOptions & NodeOptions;

/**
 * An error, where in our code it happened and on which page. Errors can quote what they stumbled
 * over, and in this app that may be a line of someone's CV.
 */
export function onlyWhatHelps(event: ErrorEvent): ErrorEvent {
  const { type, event_id, timestamp, platform, level, environment, release, sdk, debug_meta, transaction } = event;
  return {
    // On the server the transaction is a pattern, such as /jobs/[id].
    ...{ type, event_id, timestamp, platform, level, environment, release, sdk, debug_meta, transaction },
    exception: {
      values: event.exception?.values?.map((each) => ({ ...each, value: withoutQuotes(each.value ?? "") })),
    },
    request: event.request?.url ? { url: pageOf(event.request.url) } : undefined,
    // Sentry looks up which town the browser is in, unless it's told a place.
    user: { geo: {} },
  };
}

/** What's in quotes stays when it looks like a name in our code: 'title', but not 'Anna Virtanen'. */
export function withoutQuotes(message: string): string {
  const [line] = message.split("\n", 1);
  return line
    .replace(/(?<!\w)(["'`])(.*?)\1(?!\w)/g, (quoted, mark, inside) =>
      /^[\w$.-]{1,50}$/.test(inside) ? quoted : `${mark}…${mark}`,
    )
    .slice(0, 300);
}

/** Which kind of page it was, not whose application was open on it. */
function pageOf(url: string): string {
  return url.replace(/[?#].*$/, "").replace(/\/(\d+|[0-9a-f]{8}-[0-9a-f-]{27})(?=\/|$)/g, "/:id");
}
