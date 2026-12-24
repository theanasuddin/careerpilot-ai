import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { GET, POST } from "./route";

const verifyOtp = vi.fn();
const forget = vi.fn();
vi.mock("@/lib/supabase/server", () => ({ createSupabaseServerClient: async () => ({ auth: { verifyOtp } }) }));
vi.mock("next/headers", () => ({ cookies: async () => ({ delete: forget }) }));

const ADDRESS = "https://careerpilot.example/auth/confirm";
const press = (said: Record<string, string>) =>
  POST(new NextRequest(ADDRESS, { method: "POST", body: new URLSearchParams(said) }));

beforeEach(() => {
  vi.resetAllMocks();
  verifyOtp.mockResolvedValue({ error: null });
});

describe("a link from an email", () => {
  it("only leads to the button, because mail programs open links too", async () => {
    const opened = GET(new NextRequest(`${ADDRESS}?token_hash=abc&type=invite`));
    await expect(opened).rejects.toMatchObject({ digest: expect.stringContaining("/sign-in/link?token_hash=abc&type=invite") });
    expect(verifyOtp).not.toHaveBeenCalled();
  });

  it("signs in when the button is pressed", async () => {
    const answer = await press({ token_hash: "abc", type: "invite", next: "/jobs?q=python" });
    expect(verifyOtp).toHaveBeenCalledExactlyOnceWith({ type: "invite", token_hash: "abc" });
    // With a 307 the browser would send the form on to the next page.
    expect([answer.status, answer.headers.get("location")]).toEqual([303, "https://careerpilot.example/jobs?q=python"]);
    expect(forget).toHaveBeenCalledExactlyOnceWith("cp-demo");
  });

  it.each([
    ["an invite that has run out", "invite", "otp_expired", "invite_expired"],
    ["a sign-in link that has run out", "email", "otp_expired", "link_expired"],
    ["Supabase being down", "email", "unexpected_failure", "sign_in_failed"],
  ])("says so after %s", async (_, type, code, problem) => {
    verifyOtp.mockResolvedValue({ error: { code } });
    const answer = await press({ token_hash: "abc", type, next: "" });
    expect([answer.status, answer.headers.get("location")]).toEqual([303, `https://careerpilot.example/sign-in?error=${problem}`]);
    expect(forget).not.toHaveBeenCalled();
  });

  it("goes nowhere else", async () => {
    const away = await press({ token_hash: "abc", type: "email", next: "https://example.com/" });
    expect(away.headers.get("location")).toBe("https://careerpilot.example/today");
    await press({ token_hash: "abc", type: "sms", next: "" });
    expect(verifyOtp).toHaveBeenCalledOnce();
  });
});
