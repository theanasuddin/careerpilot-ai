import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SignInForm } from "./sign-in-form";

const askSupabase = vi.fn();
const post = vi.fn();
const params = vi.hoisted(() => ({ now: "" }));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(params.now) }));
vi.mock("@/lib/env", () => ({ publicEnv: () => ({ githubSignIn: false }) }));
vi.mock("@/lib/supabase/client", () => ({ getSupabase: () => ({ auth: { signInWithOtp: askSupabase } }) }));
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ POST: post }) }));

const refused = (code: string, status = 422) => ({ error: { code, status } });
const SENT = { error: null };

function send(address = "late@example.com") {
  render(<SignInForm />);
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: address } });
  fireEvent.click(screen.getByRole("button", { name: "Email me a sign-in link" }));
}

beforeEach(() => {
  vi.resetAllMocks();
  params.now = "";
  post.mockResolvedValue({ response: new Response(null, { status: 204 }) });
});
afterEach(cleanup);

describe("SignInForm", () => {
  it("renews an invitation that has run out, and then asks again", async () => {
    askSupabase.mockResolvedValueOnce(refused("signup_disabled")).mockResolvedValueOnce(SENT);
    send(" late@example.com ");
    expect(await screen.findByText("Check your inbox")).toBeTruthy();
    expect(post).toHaveBeenCalledExactlyOnceWith("/invitations/renew", { body: { email: "late@example.com" } });
    expect(askSupabase).toHaveBeenCalledTimes(2);
    expect(askSupabase.mock.lastCall![0].options.shouldCreateUser).toBe(false);
  });

  it("doesn't promise a link that nobody sends", async () => {
    askSupabase.mockResolvedValue(refused("signup_disabled"));
    send();
    expect((await screen.findByRole("alert")).textContent).toContain("We couldn't renew your invite.");
    cleanup();

    post.mockRejectedValue(new TypeError("Failed to fetch"));
    send();
    expect((await screen.findByRole("alert")).textContent).toContain("We couldn't send the link just now.");
  });

  it("says the same to a stranger, and asks nothing else", async () => {
    askSupabase.mockResolvedValue(refused("otp_disabled"));
    send("stranger@example.com");
    expect(await screen.findByText("Check your inbox")).toBeTruthy();
    expect(askSupabase).toHaveBeenCalledOnce();
    expect(post).not.toHaveBeenCalled();
  });

  it("tells them what to do when the link in an invite is too old", () => {
    params.now = "error=invite_expired";
    render(<SignInForm />);
    expect(screen.getByRole("alert").textContent).toContain("Type the email address it went to");
  });
});
