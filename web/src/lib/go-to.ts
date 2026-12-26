/** The element with this ID on the page they see. Pages someone left stay in the document, hidden,
 * and may have one of that name too. */
export function onThisPage(id: string): HTMLElement | undefined {
  const named = [...document.querySelectorAll<HTMLElement>(`#${CSS.escape(id)}`)];
  return named.find((element) => element.getClientRects().length > 0);
}

/** Selects these characters and brings them into view. A browser leaves a word where it is when the
 * text is longer than its field. */
function select(field: HTMLInputElement | HTMLTextAreaElement, start: number, end: number): void {
  field.setSelectionRange(start, end);
  // A field with only the text up to there tells how far down it is, or how far to the right.
  const twin = field.cloneNode() as typeof field;
  const width = field instanceof HTMLTextAreaElement ? `${field.offsetWidth}px` : "0";
  Object.assign(twin.style, { position: "absolute", visibility: "hidden", width, height: "0", minHeight: "0" });
  twin.value = field.value.slice(0, end);
  field.after(twin);
  field.scrollTop = twin.scrollHeight - field.clientHeight / 2;
  field.scrollLeft = twin.scrollWidth - field.clientWidth / 2;
  twin.remove();
}

/** Puts the cursor there and brings it into view. With a `section`, the page goes to its top. With
 * a `word`, that one is selected in the field. */
export function goTo(
  place: HTMLElement | null | undefined,
  { section, word }: { section?: HTMLElement | null; word?: string | null } = {},
): void {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  place?.focus({ preventScroll: true });
  if (word && (place instanceof HTMLInputElement || place instanceof HTMLTextAreaElement)) {
    const start = place.value.indexOf(word);
    if (start >= 0) select(place, start, start + word.length);
  }
  (section ?? place)?.scrollIntoView({ block: section ? "start" : "center", behavior: still ? "auto" : "smooth" });
}

/** Goes to a card further up or down, and puts the cursor on the first thing to press in it. */
export function goToCard(id: string): void {
  const card = onThisPage(id);
  const first = card?.querySelector<HTMLElement>("input:enabled:not([type=file]), button:enabled, a[href]");
  goTo(first, { section: card });
}
