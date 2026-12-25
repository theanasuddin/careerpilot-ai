import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { EmailSettings } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { emailSettingsKey } from "@/lib/api/keys";

import { EmailsSection } from "./emails-section";

const api = vi.hoisted(() => ({ GET: vi.fn(), PUT: vi.fn(), POST: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));

const HERE = Intl.DateTimeFormat().resolvedOptions().timeZone;
const SETTINGS: EmailSettings = {
  daily: true,
  hour: 7,
  timezone: HERE,
  alerts: true,
  alerts_from: 85,
  closing: true,
  interviews: true,
  weekly: true,
  available: true,
  address: "mira@example.com",
  last: null,
  tries_left: 3,
};

const answer = (data: unknown) => ({ data, response: { ok: true, status: 200 } });

function show(settings: Partial<EmailSettings> = {}) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { staleTime: Infinity, retry: false } },
  });
  queryClient.setQueryData(emailSettingsKey, { ...SETTINGS, ...settings });
  render(
    <QueryClientProvider client={queryClient}>
      <EmailsSection />
    </QueryClientProvider>,
  );
}

const daily = () => screen.getByRole<HTMLInputElement>("switch", { name: "Daily email" });
const alerts = () => screen.getByRole<HTMLInputElement>("switch", { name: /right away/ });

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("EmailsSection", () => {
  it("saves what someone chooses", async () => {
    show();
    api.PUT.mockImplementation((_: string, { body }: { body: object }) =>
      Promise.resolve(answer({ ...SETTINGS, ...body })),
    );
    fireEvent.change(screen.getByLabelText("When"), { target: { value: "18" } });
    fireEvent.click(screen.getByRole("radio", { name: "90" }));
    fireEvent.click(screen.getByRole("switch", { name: /the evening before a saved job closes/ }));
    fireEvent.click(screen.getByRole("switch", { name: /evening before an interview/ }));
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await screen.findByText("Saved");
    expect(api.PUT).toHaveBeenCalledWith("/emails/settings", {
      body: {
        daily: true,
        hour: 18,
        timezone: HERE,
        alerts: true,
        alerts_from: 90,
        closing: false,
        interviews: false,
        weekly: true,
      },
    });
  });

  it("asks for a time and a score only when they matter", () => {
    show();
    fireEvent.click(daily());
    fireEvent.click(alerts());
    expect(screen.queryByLabelText("When")).toBeNull();
    expect(screen.queryByRole("radio")).toBeNull();
    fireEvent.click(daily());
    expect(screen.getByLabelText<HTMLSelectElement>("When").value).toBe("7");
  });

  it("offers the clock of the place someone is in", async () => {
    show({ timezone: "America/Argentina/Buenos_Aires" });
    expect(screen.getByText(/By the clock in Buenos Aires/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^Use the one in/ }));
    expect(screen.queryByRole("button", { name: /^Use the one in/ })).toBeNull();
    const save = screen.getByRole<HTMLButtonElement>("button", { name: "Save changes" });
    await waitFor(() => expect(save.disabled).toBe(false));
  });

  it("sends one to try, and says where it went", async () => {
    show();
    const last = { subject: "Data Engineer", created_at: "", sent_at: new Date().toISOString(), error: null };
    api.POST.mockResolvedValue(answer({ ...SETTINGS, last, tries_left: 2 }));
    fireEvent.click(screen.getByRole("button", { name: "Send me one now" }));

    expect(await screen.findByText("Sent to mira@example.com.")).toBeTruthy();
    expect(screen.getByText(/^The last one went out today at/)).toBeTruthy();
    expect(screen.getByText(/2 more times today/)).toBeTruthy();
  });

  it("says what went wrong", async () => {
    show();
    api.POST.mockRejectedValue(new ApiError(502, "not_sent", "x"));
    fireEvent.click(screen.getByRole("button", { name: "Send me one now" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
  });

  it("explains an email that never came", () => {
    show({
      last: {
        subject: "Data Engineer",
        created_at: new Date().toISOString(),
        sent_at: null,
        error: "The mail server refused the address.",
      },
      tries_left: 0,
    });
    expect(screen.getByText(/didn't go out. The mail server refused the address/)).toBeTruthy();
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Send me one now" }).disabled).toBe(true);
  });

  it("keeps the choice for when there's a mail account", () => {
    show({ available: false });
    expect(screen.getByText(/can't send emails yet/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Send me one now" })).toBeNull();
    expect(daily().checked).toBe(true);
  });
});
