import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LimitsSection } from "./limits-section";

const get = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ GET: get }) }));

const SHARES = [
  { what: "read_cv", left: 5, a_day: 5 },
  { what: "write_letter", left: 0, a_day: 8 },
  { what: "run_agent", left: 9, a_day: 10 },
];

function show(inDemo = false) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <LimitsSection inDemo={inDemo} />
    </QueryClientProvider>,
  );
}

afterEach(cleanup);

describe("LimitsSection", () => {
  it("says what's left of everything, and when it's all back", async () => {
    const renews_at = new Date(2027, 0, 14, 2).toISOString();
    get.mockResolvedValue({ data: { shares: SHARES, renews_at }, response: new Response() });
    show();
    const lines = within(await screen.findByRole("list")).getAllByRole("listitem");
    expect(lines.map((line) => line.textContent)).toEqual([
      "Goals for the agent 9 of 10 left",
      "Cover letters All 8 used",
      "CVs read by a model 5 of 5 left",
    ]);
    expect(screen.getByText("All of it is back at 02:00.")).toBeTruthy();
  });

  it("offers another try when it can't find out", async () => {
    get.mockResolvedValue({ error: {}, response: new Response(null, { status: 500 }) });
    show();
    expect(await screen.findByRole("button", { name: "Try again" })).toBeTruthy();
  });

  it("says in the demo what an account would get", () => {
    get.mockReturnValue(new Promise(() => {}));
    show(true);
    expect(screen.getByText(/With an account you get this much per day/)).toBeTruthy();
  });
});
