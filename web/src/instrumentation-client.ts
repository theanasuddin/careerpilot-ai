// Sentry's code comes after the page, so that nobody waits for it, and only when there's an
// address for errors. Until it's there, this keeps what goes wrong.
if (process.env.NEXT_PUBLIC_SENTRY_DSN) {
  const missed: unknown[] = [];
  const keep = (event: ErrorEvent | PromiseRejectionEvent) => {
    missed.push("reason" in event ? event.reason : event.error);
  };
  window.addEventListener("error", keep);
  window.addEventListener("unhandledrejection", keep);

  import("@/lib/sentry-browser")
    .then(({ listen }) => listen(missed))
    // Blocked, or offline. The app works without it.
    .catch(() => {})
    .finally(() => {
      window.removeEventListener("error", keep);
      window.removeEventListener("unhandledrejection", keep);
    });
}
