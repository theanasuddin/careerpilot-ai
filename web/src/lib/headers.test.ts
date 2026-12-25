import { afterEach, beforeEach, expect, it, vi } from "vitest";

const SERVICES = ["NEXT_PUBLIC_API_URL", "NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SENTRY_DSN"];

/** The headers of every page, with these settings at build time and no others. */
async function headersWith(settings: Record<string, string>): Promise<Record<string, string>> {
  for (const name of SERVICES) vi.stubEnv(name, undefined);
  for (const [name, value] of Object.entries(settings)) vi.stubEnv(name, value);
  const { default: config } = await import("../../next.config");
  const [everywhere, ...others] = await config.headers!();
  expect(everywhere!.source).toBe("/:path*");
  expect(others).toEqual([]);
  return Object.fromEntries(everywhere!.headers.map(({ key, value }) => [key, value]));
}

beforeEach(() => vi.resetModules());
afterEach(() => vi.unstubAllEnvs());

it("lets pages talk to our own services and nobody else", async () => {
  const headers = await headersWith({
    NEXT_PUBLIC_API_URL: "https://api.example.com/",
    NEXT_PUBLIC_SUPABASE_URL: "https://project.supabase.co",
    NODE_ENV: "production",
  });
  const policy = headers["Content-Security-Policy"]!.split("; ");
  expect(policy).toContain("connect-src 'self' https://api.example.com https://project.supabase.co");
  expect(policy).toContain("script-src 'self' 'unsafe-inline'");
  expect(policy).toContain("frame-ancestors 'none'");
  expect(headers["X-Frame-Options"]).toBe("DENY");
});

it("lets people say their answers out loud, and nobody else listen in", async () => {
  const headers = await headersWith({ NODE_ENV: "production" });
  expect(headers["Permissions-Policy"]).toBe("camera=(), geolocation=(), microphone=(self)");
  expect(headers["Content-Security-Policy"]).toContain("media-src 'self' blob:;");
});

it("lets pages tell Sentry when something breaks, if it's in use", async () => {
  const headers = await headersWith({ NEXT_PUBLIC_SENTRY_DSN: "https://key@o1.ingest.de.sentry.io/2" });
  expect(headers["Content-Security-Policy"]).toContain("connect-src 'self' https://o1.ingest.de.sentry.io;");
});

it("lets React look around while someone works on it", async () => {
  const headers = await headersWith({ NODE_ENV: "development" });
  expect(headers["Content-Security-Policy"]).toContain("'unsafe-eval'");
});
