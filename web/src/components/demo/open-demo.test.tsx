import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { demoToken, startDemo } from "@/lib/demo";

import { OpenDemo } from "./open-demo";

const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ POST: post }) }));
vi.mock("@/lib/demo", () => ({ demoToken: vi.fn(() => null), startDemo: vi.fn() }));

const assign = vi.fn();
const answer = (status: number, body: unknown) => {
  const response = new Response(null, { status });
  return status === 200 ? { data: body, response } : { error: body, response };
};
const open = () => fireEvent.click(screen.getByRole("button"));

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(demoToken).mockReturnValue(null);
  vi.stubGlobal("location", { assign });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("OpenDemo", () => {
  it("makes a copy only once somebody asks for it", async () => {
    post.mockResolvedValue(answer(200, { token: "demo_abc", until: "2026-12-24T10:00:00Z" }));
    render(<OpenDemo>Open the demo</OpenDemo>);
    expect(post).not.toHaveBeenCalled();
    open();
    expect((screen.getByRole("button") as HTMLButtonElement).disabled).toBe(true);
    await waitFor(() => expect(assign).toHaveBeenCalledExactlyOnceWith("/today"));
    expect(post).toHaveBeenCalledExactlyOnceWith("/demo");
    expect(startDemo).toHaveBeenCalledExactlyOnceWith("demo_abc");
  });

  it("goes on with the copy they have", async () => {
    vi.mocked(demoToken).mockReturnValue("demo_abc");
    render(<OpenDemo>Open the demo</OpenDemo>);
    open();
    await waitFor(() => expect(assign).toHaveBeenCalledOnce());
    expect(post).not.toHaveBeenCalled();
    expect(startDemo).not.toHaveBeenCalled();
  });

  it("says why there's none, and lets them try again", async () => {
    post.mockResolvedValue(answer(503, { error: { code: "demo_full", message: "The demo is full right now." } }));
    render(<OpenDemo>Open the demo</OpenDemo>);
    open();
    expect(await screen.findByText("The demo is full right now.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Open the demo" }) as HTMLButtonElement).disabled).toBe(false);
    expect(assign).not.toHaveBeenCalled();
  });
});
