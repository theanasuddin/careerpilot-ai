import { linkIn, type Given } from "@/lib/adding";

/** What someone brings along to the page for adding a job. */
export type Arrival = {
  /** Where the ad is, when we don't have its text yet. */
  link?: string;
  /** For the box. */
  draft?: string;
  /** To look at right away. */
  given?: Given;
  /** Files that a phone couldn't hand over. */
  lost?: boolean;
};

let carried: Given | null = null;

/** Take something along to that page from another one in the app. */
export function carry(given: Given) {
  carried = given;
}

/** Only handed out once. */
export function takeCarried(): Arrival | null {
  const given = carried;
  carried = null;
  return given && { given, draft: given.kind === "text" ? given.text : undefined };
}

const NAMES = ["title", "text", "url"] as const;

/** What's in the address: from the bookmark button behind the "#" (lib/bookmark.ts), and in front of
 * it from our own search or another app. */
export function arrivedWith(params: URLSearchParams, hash: string): Arrival | null {
  const sent = new URLSearchParams(hash.replace(/^#/, ""));
  const link = sent.get("from");
  if (link && /^https?:\/\//i.test(link)) {
    const [page, text] = [sent.get("page"), sent.get("text")];
    if (page) return { draft: link, given: { kind: "page", url: link, html: page } };
    if (!text) return { link };
    // Any site can open this page. Its own words may be read right away, but no link is opened.
    if (linkIn(text)) return { draft: text };
    return { link, draft: text, given: { kind: "text", text, html: sent.get("html") } };
  }
  const draft = joined(NAMES.map((name) => params.get(name)));
  // `ask` stands there when another site sent them (proxy.ts).
  if (draft) return { draft, given: params.has("ask") ? undefined : { kind: "text", text: draft } };
  return params.has("lost") ? { lost: true } : null;
}

function joined(words: (FormDataEntryValue | null)[]): string {
  return words
    .filter((each) => typeof each === "string")
    .map((each) => each.trim())
    .filter(Boolean)
    .join("\n");
}

/** Where the worker in public/share.js leaves what another app shares. */
const KEPT = "/jobs/share";

/** What was shared from another app on the phone, which is only handed out once. */
export async function takeShared(): Promise<Arrival> {
  const cache = await caches.open("shared");
  const kept = await cache.match(KEPT);
  if (!kept) return {};
  await cache.delete(KEPT);
  // Only the installed app is in a Share menu. In a browser it's another site that sent this.
  if (!window.matchMedia("(display-mode: standalone)").matches) return {};
  const form = await kept.formData();
  const words = joined(NAMES.map((name) => form.get(name)));
  const files = form.getAll("files").filter((each) => each instanceof File && each.size > 0) as File[];
  // Some apps add a small picture to the link.
  if (files.length && !linkIn(words)) return { given: { kind: "files", files } };
  return words ? { draft: words, given: { kind: "text", text: words } } : {};
}
