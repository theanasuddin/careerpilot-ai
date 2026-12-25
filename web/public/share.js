// On phones the installed app is in the Share menu of the others. What they send comes through here,
// so that files stay in the browser: this worker keeps it until the page for adding a job takes it out
// (src/lib/arrivals.ts).

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("fetch", (event) => {
  const { method, url } = event.request;
  if (method === "POST" && new URL(url).pathname === "/jobs/share") event.respondWith(keep(event.request));
});

async function keep(request) {
  const headers = { "Content-Type": request.headers.get("Content-Type") };
  const cache = await caches.open("shared");
  await cache.put("/jobs/share", new Response(await request.blob(), { headers }));
  return Response.redirect("/jobs/add?shared=1", 303);
}
