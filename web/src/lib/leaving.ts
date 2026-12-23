let leaving = false;

/**
 * Marks the page as on its way out. Whatever still fails in it doesn't matter then, and nothing
 * else may lead elsewhere. Returns false when it was already.
 */
export function startLeaving(): boolean {
  if (leaving) return false;
  leaving = true;
  window.addEventListener("pageshow", function comeBack({ persisted }) {
    // They're here again with the back button.
    if (!persisted) return;
    leaving = false;
    window.removeEventListener("pageshow", comeBack);
  });
  return true;
}
