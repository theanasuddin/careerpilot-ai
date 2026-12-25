/** A button for the bookmarks bar. Pressed on the page of an ad, it opens Landswell with what's on that
 * page. Many sites turn programs away, and some only write their ads once they're in a browser. But
 * whoever reads the ad has it in their browser already. */
export function bookmarkAddress(app: string): string {
  return `javascript:${encodeURIComponent(`void(${collect})(${JSON.stringify(app)})`)}`;
}

/**
 * Runs on someone else's page. It goes there as its own source, so it can't use anything from outside.
 *
 * The page travels behind the "#" of an address, which browsers keep to themselves: it doesn't reach
 * a server before the app sends it. Of LinkedIn and JobTeaser, whose terms forbid programs to read
 * them, only the address goes, or the words that someone has selected.
 */
function collect(app: string): void {
  const kept =
    /^(?:href|src|content|property|name|item(?:prop|scope|type)|typeof|vocab|datetime|role|hidden|class|id|title|aria-label|rel|type|lang)$/;
  const dropped =
    /^(?:style|svg|noscript|template|img|picture|video|audio|canvas|object|embed|input|select|textarea)$/;
  const empty = /^(?:base|br|hr|link|meta|wbr)$/;
  const signs: Record<string, string> = { "&": "&amp;", "<": "&lt;", '"': "&quot;" };
  const safe = (words: string) => words.replace(/[&<"]/g, (sign) => signs[sign]);

  const written = (node: Node): string => {
    if (node.nodeType === 3) return safe((node as Text).data.replace(/[ \t]+/g, " "));
    const element = node as Element;
    const name = element.localName;
    if (name && dropped.test(name)) return "";
    const attributes = [...(element.attributes ?? [])].filter((each) => kept.test(each.name));
    const start = `<${name}${attributes
      .map((each) => ` ${each.name}="${safe(each.value.slice(0, /^(?:href|src|content)$/.test(each.name) ? 1000 : 200))}"`)
      .join("")}>`;
    if (name === "script") {
      // The facts that sites keep for search engines, and where a job board comes from.
      const facts = /ld\+json/.test((element as HTMLScriptElement).type) ? (element.textContent ?? "") : "";
      return facts || element.hasAttribute("src") ? `${start}${facts.replace(/<\/script/gi, "<\\/script")}</script>` : "";
    }
    const slotted = name === "slot" ? (element as HTMLSlotElement).assignedNodes() : [];
    const inside = [...(slotted.length ? slotted : (element.shadowRoot ?? element).childNodes)].map(written).join("");
    if (!name) return inside;
    return empty.test(name) ? start : `${start}${inside}</${name}>`;
  };

  const address = location.href.length > 4000 ? location.origin + location.pathname : location.href;
  const selected = getSelection();
  const words = `${selected ?? ""}`.trim();
  const packed = (parts: Record<string, string>) =>
    Object.entries({ from: address, ...parts })
      // Half a sign can't be in an address.
      .map(([name, value]) => `${name}=${encodeURIComponent(value.replace(/\p{Surrogate}/gu, ""))}`)
      .join("&");

  let sent: string;
  if (selected && words.length > 200) {
    sent = packed({ text: words, html: written(selected.getRangeAt(0).cloneContents()) });
  } else if (/(?:^|\.)(?:linkedin|jobteaser)\.com$/.test(location.hostname)) {
    sent = packed({});
  } else {
    sent = packed({ page: `<!doctype html>${written(document.documentElement)}` });
  }
  // Browsers don't open much longer addresses.
  if (sent.length > 900_000) sent = packed({ text: document.body.innerText.slice(0, 100_000) });

  const there = `${app}/jobs/add#${sent}`;
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- it's another site.
  if (!window.open(there, "_blank")) location.href = there;
}
