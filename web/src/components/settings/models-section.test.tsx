import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ModelChoices } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { choicesWith, SONNET } from "@/lib/models.fixture";

import { ModelsSection } from "./models-section";

const { pick, disconnect, credit, answer } = vi.hoisted(() => ({
  pick: { mutate: vi.fn(), isPending: false, error: null as Error | null },
  disconnect: { mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null as Error | null },
  credit: { asked: vi.fn(), data: undefined as object | undefined },
  answer: { data: undefined as ModelChoices | undefined, error: null as Error | null, refetch: vi.fn() },
}));
vi.mock("@/lib/api/models", () => ({
  useModelChoices: () => answer,
  usePickModel: () => pick,
  useDisconnectAccount: () => disconnect,
  useCredit: (enabled: boolean) => {
    credit.asked(enabled);
    return { data: enabled ? credit.data : undefined };
  },
}));
vi.mock("@/components/models/connect-button", () => ({
  ConnectButton: ({ children = "Connect OpenRouter" }: { children?: string }) => <button>{children}</button>,
}));
vi.mock("@/components/models/model-picker", () => ({
  ModelPicker: ({ kind, open }: { kind: string; open: boolean }) => (open ? <p>The list for {kind}</p> : null),
}));

beforeEach(() => {
  vi.clearAllMocks();
  Object.assign(answer, { data: choicesWith(), error: null });
  Object.assign(pick, { isPending: false, error: null });
  credit.data = undefined;
});
afterEach(cleanup);

const rows = () => screen.getAllByRole("listitem").map((row) => [...row.querySelectorAll("p")].map((line) => line.textContent));
const account = () => screen.getByRole("region", { name: "Your OpenRouter account" });

describe("The models in the settings", () => {
  it("says who does what", () => {
    answer.data = choicesWith({ writing: SONNET }, {});
    render(<ModelsSection inDemo={false} />);
    expect(rows()).toEqual([
      ["Letters and answers", "Claude Sonnet 5.6", "Through your OpenRouter account"],
      ["Suggestions for your CV", "Automatic", "gpt-oss-120b, or Qwen 3.8 27B when it's busy"],
      ["Interview practice", "Automatic", "Qwen 3.8 27B, or gpt-oss-120b when it's busy"],
      ["The agent", "Automatic", "gpt-oss-120b, or Qwen 3.8 27B when it's busy"],
    ]);
  });

  it("opens the list for one of them", () => {
    render(<ModelsSection inDemo={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Change the model for: Interview practice" }));
    expect(screen.getByText("The list for interview")).toBeTruthy();
  });

  it("offers to use the one they picked for everything", () => {
    answer.data = choicesWith({ writing: SONNET }, {});
    render(<ModelsSection inDemo={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Use Claude Sonnet 5.6 for everything" }));
    expect(pick.mutate).toHaveBeenCalledExactlyOnceWith({
      kinds: ["writing", "cv", "interview", "agent"], name: SONNET.name, own: true,
    });
  });

  it("only has a sentence about them in the demo", () => {
    render(<ModelsSection inDemo />);
    expect(screen.getByText(/^The demo asks no models\./)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("can be asked again when it didn't load", () => {
    Object.assign(answer, { data: undefined, error: new ApiError(0, "network", "The server didn't answer.") });
    render(<ModelsSection inDemo={false} />);
    expect(screen.getByRole("alert").textContent).toBe("The server didn't answer.");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(answer.refetch).toHaveBeenCalledOnce();
  });
});

describe("Someone's own account", () => {
  it("is offered while there's none", () => {
    render(<ModelsSection inDemo={false} />);
    expect(screen.getByRole("heading", { name: "Stronger models, through an account of your own" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Connect OpenRouter" })).toBeTruthy();
  });

  it("isn't mentioned by a server that can't keep a key", () => {
    answer.data = { ...choicesWith(), connect_at: null };
    render(<ModelsSection inDemo={false} />);
    expect(screen.queryByText(/OpenRouter/)).toBeNull();
  });

  it("says what's been used, and what's left", () => {
    answer.data = choicesWith({ agent: SONNET }, {});
    credit.data = { used_this_month: 1.234, left: 3.766, free_left: 47, free_a_day: 50 };
    render(<ModelsSection inDemo={false} />);
    expect(account().textContent).toContain(
      "$1.23 used this month, $3.77 left of the limit you've set for Landswell, " +
        "47 of 50 questions to free models left today. When a model there can't answer, a free one takes over.",
    );
    expect(within(account()).getByRole("link").getAttribute("href")).toBe("https://openrouter.ai/keys/abc");
    expect(account().textContent).not.toContain("Nothing goes through it yet");
  });

  it("says when nothing goes through it yet", () => {
    answer.data = choicesWith({}, {});
    render(<ModelsSection inDemo={false} />);
    expect(account().textContent).toContain("Nothing goes through it yet.");
  });

  it.each([
    ["no_credit", "Add credit at OpenRouter", "https://openrouter.ai/settings/credits"],
    ["limit", "Change the limit at OpenRouter", "https://openrouter.ai/keys/abc"],
  ] as const)("says what to do about it: %s", (trouble, words, href) => {
    answer.data = choicesWith({ writing: SONNET }, { trouble, said: "Claude Sonnet 5.6 didn't answer." });
    render(<ModelsSection inDemo={false} />);
    const said = within(account()).getByRole("status");
    expect(said.textContent).toContain("Claude Sonnet 5.6 didn't answer.");
    const link = within(said).getByRole("link", { name: `${words} (opens in a new tab)` });
    expect(link.getAttribute("href")).toBe(href);
  });

  it("leaves the rest to time", () => {
    answer.data = choicesWith({ writing: SONNET }, { trouble: "busy", said: "Claude Sonnet 5.6 was busy." });
    render(<ModelsSection inDemo={false} />);
    const said = within(account()).getByRole("status");
    expect(within(said).queryByRole("link")).toBeNull();
    expect(within(said).queryByRole("button")).toBeNull();
  });

  it("can be connected again when the key has stopped working, and doesn't ask what's left", () => {
    answer.data = choicesWith({ writing: SONNET }, { trouble: "disconnected", said: "The key doesn't work any more." });
    render(<ModelsSection inDemo={false} />);
    expect(screen.getByRole("button", { name: "Connect it again" })).toBeTruthy();
    expect(credit.asked).toHaveBeenLastCalledWith(false);
  });

  it("is disconnected after a question", () => {
    answer.data = choicesWith({ writing: SONNET }, {});
    render(<ModelsSection inDemo={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Disconnect" }));
    expect(disconnect.mutate).not.toHaveBeenCalled();
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByRole("heading").textContent).toBe("Disconnect your OpenRouter account?");
    fireEvent.click(dialog.getByRole("button", { name: "Disconnect" }));
    expect(disconnect.mutate).toHaveBeenCalledOnce();
  });
});
