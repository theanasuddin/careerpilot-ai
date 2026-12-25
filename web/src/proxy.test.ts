import { readdirSync } from "node:fs";
import { NextRequest, NextResponse } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { updateSession } from "@/lib/supabase/proxy";

import { config, proxy } from "./proxy";

vi.mock("@/lib/supabase/proxy", () => ({
  updateSession: vi.fn(),
  redirectKeepingCookies: (url: URL) => NextResponse.redirect(url),
}));

const PAGES = readdirSync("src/app/(app)", { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => `/${entry.name}`);

async function visit(path: string, signedIn: boolean, headers = {}): Promise<string | null> {
  vi.mocked(updateSession).mockResolvedValue({ response: NextResponse.next(), signedIn });
  const response = await proxy(new NextRequest(`http://localhost${path}`, { headers }));
  return response.headers.get("location");
}

describe("proxy", () => {
  beforeEach(() => vi.clearAllMocks());

  it.each(PAGES)("runs on %s and sends signed-out visitors to sign-in", async (page) => {
    expect(config.matcher).toContain(`${page}/:path*`);
    expect(await visit(`${page}?a=1`, false)).toBe(
      `http://localhost/sign-in?next=${encodeURIComponent(`${page}?a=1`)}`,
    );
    expect(await visit(page, true)).toBeNull();
  });

  it("lets visitors of the demo in without an account", async () => {
    vi.mocked(updateSession).mockResolvedValue({ response: NextResponse.next(), signedIn: false });
    const open = (path: string) =>
      proxy(new NextRequest(`http://localhost${path}`, { headers: { cookie: "cp-demo=demo_abc" } }));
    for (const page of PAGES) expect((await open(`${page}/1`)).headers.get("location")).toBeNull();
    expect(updateSession).not.toHaveBeenCalled();
    // The front page still looks for an account, because someone can have both.
    await open("/");
    expect(updateSession).toHaveBeenCalledOnce();
  });

  it("lets the page for adding a job wait when another site brings a link", async () => {
    const brought = "/jobs/add?url=https%3A%2F%2Fexample.fi%2F1&to=board";
    const from = (site: string) => ({ "sec-fetch-site": site, cookie: "cp-demo=demo_abc" });
    expect(await visit(brought, true, from("cross-site"))).toBe(`http://localhost${brought}&ask=1`);
    expect(await visit(brought, true)).toBe(`http://localhost${brought}&ask=1`);
    expect(await visit(`${brought}&ask=1`, true, from("cross-site"))).toBeNull();
    for (const site of ["same-origin", "none"]) expect(await visit(brought, true, from(site))).toBeNull();
    expect(await visit("/jobs/add?to=board", true, from("cross-site"))).toBeNull();
  });

  it("lets a phone hand over what it shares before anyone is signed in", async () => {
    expect(await visit("/jobs/share", false)).toBeNull();
    expect(updateSession).not.toHaveBeenCalled();
  });

  it("sends signed-in visitors past the front page and sign-in", async () => {
    expect(await visit("/", true)).toBe("http://localhost/today");
    expect(await visit("/sign-in?next=%2Fprofile", true)).toBe("http://localhost/profile");
    expect(await visit("/", false)).toBeNull();
  });
});
