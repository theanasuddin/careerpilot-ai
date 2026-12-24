import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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

/** What the API answers to each address. The others are never done loading. */
function says(answers: Record<string, unknown>) {
  get.mockImplementation((path: string) =>
    path in answers
      ? Promise.resolve({ data: answers[path], response: new Response() })
      : new Promise(() => {}),
  );
}

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("LimitsSection", () => {
  it("says what's left of everything, and when it's all back", async () => {
    const renews_at = new Date(2027, 0, 14, 2).toISOString();
    says({ "/me/shares": { shares: SHARES, renews_at } });
    show();
    const lines = within(await screen.findByRole("list")).getAllByRole("listitem");
    expect(lines.map((line) => line.textContent)).toEqual([
      "Goals for the agent 9 of 10 left",
      "Cover letters All 8 used",
      "CVs read by a model 5 of 5 left",
    ]);
    expect(screen.getByText("All of it is back at 02:00.")).toBeTruthy();
  });

  it("shows what the models did, and which one is full", async () => {
    const back_at = new Date(2027, 0, 14, 18, 42).toISOString();
    const groq = { provider: "Groq", questions_a_day: 100, tokens_a_day: 200_000 };
    const models = [
      { ...groq, name: "gpt-oss-120b", questions: 34, tokens: 121_400, seconds: 2.1, back_at: null },
      { ...groq, name: "qwen3.8-27b", questions: 100, tokens: 900, seconds: 1, back_at },
      { provider: "Cloudflare", questions_a_day: null, tokens_a_day: null, name: "gemma-4", questions: 0, tokens: 0, seconds: null, back_at: null },
    ];
    says({ "/models": { models } });
    show();
    const rows = within(await screen.findByRole("table")).getAllByRole("row").slice(1);
    const cells = rows.map((row) => [...row.children].map((cell) => cell.textContent));
    expect(cells).toEqual([
      ["gpt-oss-120bGroq", "34 of 100", "121.4K of 200K", "2.1 s"],
      ["qwen3.8-27bGroq, full until 18:42", "100 of 100", "900 of 200K", "1 s"],
      ["gemma-4Cloudflare", "0", "0", ""],
    ]);
  });

  it("offers another try when it can't find out", async () => {
    get.mockResolvedValue({ error: {}, response: new Response(null, { status: 500 }) });
    show();
    expect(await screen.findByRole("button", { name: "Try again" })).toBeTruthy();
  });

  it("says in the demo what an account would get", () => {
    says({});
    show(true);
    expect(screen.getByText(/With an account you get this much per day/)).toBeTruthy();
    // It asks no models, so it doesn't show what they do either.
    expect(get).not.toHaveBeenCalledWith("/models");
  });
});
