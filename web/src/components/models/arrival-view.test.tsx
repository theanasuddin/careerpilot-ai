import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";
import { askingAddress } from "@/lib/models";
import { choicesWith, SONNET } from "@/lib/models.fixture";

import { ArrivalView } from "./arrival-view";

const { replace, connect, pick } = vi.hoisted(() => ({
  replace: vi.fn(),
  connect: { mutateAsync: vi.fn() },
  pick: { mutateAsync: vi.fn() },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));
vi.mock("@/lib/api/models", () => ({
  useModelChoices: () => ({ data: choicesWith() }),
  useConnectAccount: () => connect,
  usePickModel: () => pick,
}));

beforeEach(() => {
  localStorage.clear();
  vi.clearAllMocks();
  connect.mutateAsync.mockResolvedValue({});
  pick.mutateAsync.mockResolvedValue({});
});
afterEach(cleanup);

const WANTED = { kinds: ["agent" as const], name: SONNET.name, title: SONNET.title };

/** They pressed the button, said yes at OpenRouter, and are back. */
async function comeBack({ wanted, search }: { wanted?: typeof WANTED; search?: string } = {}) {
  const asked = new URL(await askingAddress("https://openrouter.ai/auth", "/agent", wanted));
  const state = asked.searchParams.get("state");
  window.history.replaceState(null, "", `/settings/openrouter${search ?? `?code=abc&state=${state}`}`);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ArrivalView />
    </QueryClientProvider>,
  );
}

it("fetches the key, picks what they wanted, and brings them back", async () => {
  await comeBack({ wanted: WANTED });
  expect(screen.getByRole("status").textContent).toBe("Fetching our key from OpenRouter. It takes a second.");
  await waitFor(() => expect(replace).toHaveBeenCalledExactlyOnceWith("/agent"));
  expect(connect.mutateAsync).toHaveBeenCalledExactlyOnceWith({
    code: "abc", verifier: expect.stringMatching(/^[\w-]{43}$/),
  });
  expect(pick.mutateAsync).toHaveBeenCalledExactlyOnceWith({ kinds: ["agent"], name: SONNET.name, own: true });
  // What came along works once, and doesn't stay in the address.
  expect(window.location.search).toBe("");
});

it("picks nothing when they only wanted the account", async () => {
  await comeBack();
  await waitFor(() => expect(replace).toHaveBeenCalled());
  expect(pick.mutateAsync).not.toHaveBeenCalled();
});

it("is connected all the same when the model couldn't be picked", async () => {
  pick.mutateAsync.mockRejectedValue(new ApiError(404, "not_found", "It's gone."));
  await comeBack({ wanted: WANTED });
  await waitFor(() => expect(replace).toHaveBeenCalledExactlyOnceWith("/agent"));
});

it("says so when they've said no", async () => {
  await comeBack({ search: "" });
  expect(await screen.findByText(/^Either you said no at OpenRouter/)).toBeTruthy();
  expect(connect.mutateAsync).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Back to the settings" }).getAttribute("href")).toBe("/settings#models");
});

it("says what went wrong after a yes", async () => {
  connect.mutateAsync.mockRejectedValue(new ApiError(502, "openrouter", "OpenRouter didn't give us a key."));
  await comeBack({ wanted: WANTED });
  expect((await screen.findByRole("alert")).textContent).toBe("OpenRouter didn't give us a key.");
  expect(replace).not.toHaveBeenCalled();
});
