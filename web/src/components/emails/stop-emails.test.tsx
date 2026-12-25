import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { EmailSwitches } from "@/lib/api/client";

import { StopEmails } from "./stop-emails";

const api = vi.hoisted(() => ({ GET: vi.fn(), PUT: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
const address = vi.hoisted(() => ({ params: new URLSearchParams() }));
vi.mock("next/navigation", () => ({ useSearchParams: () => address.params }));

const answer = (data: unknown) => ({ data, response: { ok: true, status: 200 } });

function show(token?: string) {
  address.params = new URLSearchParams(token ? { token } : {});
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <StopEmails />
    </QueryClientProvider>,
  );
}

const ALL_ON: EmailSwitches = { daily: true, alerts: true, closing: true, interviews: true, weekly: true };
const ALL_OFF: EmailSwitches = { daily: false, alerts: false, closing: false, interviews: false, weekly: false };

let stored: EmailSwitches;
beforeEach(() => {
  vi.clearAllMocks();
  stored = ALL_ON;
  api.GET.mockImplementation(() => Promise.resolve(answer(stored)));
  api.PUT.mockImplementation((_: string, { body }: { body: EmailSwitches }) => {
    stored = body;
    return Promise.resolve(answer(body));
  });
});
afterEach(cleanup);

const daily = () => screen.getByRole<HTMLInputElement>("switch", { name: "Daily email" });

describe("StopEmails", () => {
  it("changes nothing until someone presses a button", async () => {
    show("abc");
    expect((await screen.findByRole<HTMLInputElement>("switch", { name: "Daily email" })).checked).toBe(true);
    expect(api.PUT).not.toHaveBeenCalled();
  });

  it("stops one kind, or all of them, and lets people change their mind", async () => {
    show("abc");
    fireEvent.click(await screen.findByRole("switch", { name: "Daily email" }));
    await waitFor(() => expect(stored).toEqual({ ...ALL_ON, daily: false }));

    await waitFor(() => expect(daily().disabled).toBe(false));
    fireEvent.click(screen.getByRole("switch", { name: "Your week, on Fridays" }));
    await waitFor(() => expect(stored).toEqual({ ...ALL_ON, daily: false, weekly: false }));

    await waitFor(() => expect(daily().disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Stop all of them" }));
    expect(await screen.findByText(/^Done. Landswell won't send you/)).toBeTruthy();
    expect(stored).toEqual(ALL_OFF);
    expect(screen.queryByRole("button", { name: "Stop all of them" })).toBeNull();

    fireEvent.click(daily());
    await waitFor(() => expect(stored).toEqual({ ...ALL_OFF, daily: true }));
  });

  it("puts a switch back when it didn't work", async () => {
    show("abc");
    await screen.findByRole("switch", { name: "Daily email" });
    api.PUT.mockResolvedValue({ error: {}, response: { ok: false, status: 500 } });
    fireEvent.click(daily());
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(daily().checked).toBe(true);
  });

  it("points to the settings when the link is no good", async () => {
    show();
    expect(screen.getByRole("link", { name: "in Settings" })).toBeTruthy();
    expect(api.GET).not.toHaveBeenCalled();
    cleanup();
    api.GET.mockResolvedValue({ error: {}, response: { ok: false, status: 404 } });
    show("old");
    expect(await screen.findByText(/This link doesn't work any more/)).toBeTruthy();
  });
});
