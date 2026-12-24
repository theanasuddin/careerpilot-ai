import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { bestMatchesKey, nextRoundKey, picksKey } from "@/lib/api/keys";

import { NextPicks, whenLabel } from "./next-picks";

const get = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ GET: get }) }));

afterEach(cleanup);

function show(at: Date | null, byEmail = true) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  queryClient.setQueryData(nextRoundKey, { at: at?.toISOString() ?? null, by_email: byEmail });
  queryClient.setQueryData(picksKey, null);
  render(
    <QueryClientProvider client={queryClient}>
      <NextPicks />
    </QueryClientProvider>,
  );
  return queryClient;
}

describe("NextPicks", () => {
  it("says when they come, and where to change that", () => {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    tomorrow.setHours(7, 0, 0, 0);
    show(tomorrow);
    expect(document.body.textContent).toBe("The next picks come tomorrow at 7:00, here and by email. Change the hour");
    expect(screen.getByRole("link").getAttribute("href")).toBe("/settings#emails");
    cleanup();
    show(tomorrow, false);
    expect(document.body.textContent).toContain("tomorrow at 7:00, here.");
  });

  it("says that they're on their way", () => {
    show(null);
    expect(screen.getByRole("status").textContent).toBe(
      "Picking today's jobs for you. That takes a minute or two, and then they're here and in your inbox.",
    );
  });

  it("asks for the best matches again once the picks are there, because those leave them out", async () => {
    get.mockResolvedValue({ data: { chat_id: "1", jobs: [] }, response: new Response() });
    const queryClient = show(null);
    queryClient.setQueryData(bestMatchesKey, { items: [] });
    await queryClient.refetchQueries({ queryKey: picksKey });
    await waitFor(() => expect(queryClient.getQueryState(bestMatchesKey)?.isInvalidated).toBe(true));
    // The next look brings the same ones.
    queryClient.setQueryData(bestMatchesKey, { items: [] });
    await queryClient.refetchQueries({ queryKey: picksKey });
    expect(queryClient.getQueryState(bestMatchesKey)?.isInvalidated).toBe(false);
  });

  it("knows today from tomorrow", () => {
    const now = new Date(2026, 11, 24, 10, 0);
    expect(whenLabel(new Date(2026, 11, 24, 10, 20), now)).toBe("today at 10:20");
    expect(whenLabel(new Date(2026, 11, 25, 7, 0), now)).toBe("tomorrow at 7:00");
  });
});
