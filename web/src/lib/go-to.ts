/** Puts the cursor there and brings it into view. With a `section`, the page goes to its top. */
export function goTo(place: HTMLElement | null | undefined, section?: HTMLElement | null): void {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  place?.focus({ preventScroll: true });
  (section ?? place)?.scrollIntoView({ block: section ? "start" : "center", behavior: still ? "auto" : "smooth" });
}
