import { addJobHref } from "@/lib/adding";

/** Longer texts don't fit into an address. */
const LONGEST = 3000;

/**
 * What a phone shares with the installed app goes to its worker (public/share.js). It only comes here
 * when there isn't one yet, right after someone has installed the app. Words can travel on in the
 * address, and files have to be picked by hand this once.
 */
export async function POST(request: Request): Promise<Response> {
  const there = new URLSearchParams();
  const form = await request.formData().catch(() => new FormData());
  for (const name of ["title", "text", "url"]) {
    const said = form.get(name);
    if (typeof said === "string" && said.trim()) there.set(name, said.trim());
  }
  const tooLong = there.toString().length > LONGEST;
  if (tooLong || !there.size) return goTo(`${addJobHref()}?lost=1`);
  return goTo(`${addJobHref()}?${there}`);
}

/** Someone went back to it, or signed in on the way. */
export function GET(): Response {
  return goTo(addJobHref());
}

function goTo(place: string): Response {
  return new Response(null, { status: 303, headers: { Location: place } });
}
