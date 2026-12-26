import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ModelChoices, Offer } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { choicesWith, OFFER, SONNET } from "@/lib/models.fixture";

import { ModelButton, ModelChoice } from "./model-button";

const { pick, offered, inDemo } = vi.hoisted(() => ({
  pick: { mutate: vi.fn(), isPending: false, error: null as Error | null, variables: undefined as unknown },
  offered: { data: undefined as unknown, isPending: false, isLoading: false, error: null as Error | null, refetch: vi.fn() },
  inDemo: vi.fn(() => false),
}));
let choices: ModelChoices | undefined;
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: inDemo }));
vi.mock("@/lib/api/models", () => ({
  useModelChoices: () => ({ data: choices }),
  useOfferedModels: () => offered,
  usePickModel: () => pick,
}));
vi.mock("./connect-button", () => ({
  ConnectButton: (props: object) => <button data-testid="connect">{JSON.stringify(props)}</button>,
}));

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  Element.prototype.scrollIntoView = vi.fn();
  window.matchMedia = vi.fn(() => ({ matches: true }) as MediaQueryList);
  Object.assign(pick, { isPending: false, error: null, variables: undefined });
  pick.mutate.mockReset();
  Object.assign(offered, { data: OFFER satisfies Offer, isPending: false, error: null });
  choices = choicesWith();
  inDemo.mockReturnValue(false);
});
afterEach(cleanup);

function open(name = /^Model: Automatic/) {
  render(<ModelButton kind="writing" />);
  fireEvent.click(screen.getByRole("button", { name }));
  return within(screen.getByRole("dialog"));
}
const options = () => screen.getAllByRole("option").map((option) => option.textContent?.replace(/\s+/g, " ").trim());

describe("The list of models", () => {
  it("begins with the free ones, and then has those that stand out", () => {
    const dialog = open();
    expect(dialog.getByRole("heading", { name: "A model for your letters and answers" })).toBeTruthy();
    expect(options().slice(0, 7)).toEqual([
      "Automatic (your choice) Qwen 3.8 27B, or gpt-oss-120b when it's busy.",
      "Qwen 3.8 27B Our pick for letters and interview practice.",
      "gpt-oss-120b Our pick for your CV and the agent.",
      "Claude Sonnet 5.6 Strongest Anthropic, about 4 cents for a letter Strength 59",
      "DeepSeek V4.1 Flash Best for its price DeepSeek, under a cent for a letter Strength 40",
      "GLM 5.3 Best free one Z.ai, free",
      "Model 0 Some Maker, about 2 cents for a letter Strength 50",
    ]);
  });

  it("shows a few of them at first, and all when they want to", async () => {
    open();
    expect(options()).toHaveLength(3 + 8 + 1);
    fireEvent.click(screen.getByRole("option", { name: "Show all 12" }));
    expect(options()).toHaveLength(3 + 12);
    // Whoever uses the keyboard goes on with the first new one.
    await waitFor(() =>
      expect(screen.getByRole("option", { name: /^Model 5/ }).getAttribute("aria-selected")).toBe("true"),
    );
  });

  it("finds one among all of them by its name or its maker", async () => {
    const dialog = open();
    const box = dialog.getByPlaceholderText("Find a model, or who makes it");
    await waitFor(() => expect(document.activeElement).toBe(box));
    fireEvent.change(box, { target: { value: "maker 8" } });
    expect(options()).toEqual(["Model 8 Some Maker, about 2 cents for a letter Strength 42"]);
    fireEvent.change(box, { target: { value: "free" } });
    expect(options().map((text) => text?.slice(0, 7))).toEqual(["Automat", "Qwen 3.", "gpt-oss", "GLM 5.3"]);
    fireEvent.change(box, { target: { value: "gemini" } });
    expect(dialog.getByText(/^There's none of that name/)).toBeTruthy();
  });

  it("takes one, and closes when it's saved", async () => {
    choices = choicesWith({}, {});
    open();
    fireEvent.click(screen.getByRole("option", { name: /^Claude Sonnet 5.6/ }));
    const [wanted, { onSuccess }] = pick.mutate.mock.lastCall!;
    expect(wanted).toEqual({ kinds: ["writing"], name: SONNET.name, own: true });
    onSuccess();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("leaves it to us again, or to one of the shared ones", () => {
    choices = choicesWith({ writing: SONNET }, {});
    open(/^Model: Claude Sonnet 5.6/);
    expect(screen.getByRole("option", { name: /^Claude Sonnet 5.6 \(your choice\)/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("option", { name: /^Automatic/ }));
    expect(pick.mutate.mock.lastCall?.[0]).toEqual({ kinds: ["writing"], name: null, own: false });
    fireEvent.click(screen.getByRole("option", { name: /^gpt-oss-120b/ }));
    expect(pick.mutate.mock.lastCall?.[0]).toEqual({ kinds: ["writing"], name: "gpt-oss-120b", own: false });
  });

  it("always has the one they picked, wherever it stands", () => {
    choices = choicesWith({ writing: { name: "maker/model-8", title: "Model 8", own: true } }, {});
    open(/^Model: Model 8/);
    expect(screen.getByRole("option", { name: /^Model 8 \(your choice\)/ })).toBeTruthy();
  });

  it("says why it wasn't saved", () => {
    pick.error = new ApiError(404, "not_found", "This model isn't there any more.");
    const dialog = open();
    expect(dialog.getByRole("alert").textContent).toBe("This model isn't there any more.");
  });

  it("still has the free ones when OpenRouter doesn't answer", () => {
    Object.assign(offered, { data: undefined, error: new ApiError(503, "openrouter_down", "OpenRouter doesn't answer.") });
    const dialog = open();
    expect(options()).toHaveLength(3);
    fireEvent.click(dialog.getByRole("button", { name: "Try again" }));
    expect(offered.refetch).toHaveBeenCalledOnce();
  });

  it("says so when nobody knows who holds on to what they read", () => {
    const link = { name: /^your privacy settings there/ };
    let dialog = open();
    expect(dialog.getByText("None of these keeps anything of what it reads.")).toBeTruthy();
    expect(dialog.queryByRole("link", link)).toBeNull();
    cleanup();
    offered.data = { ...OFFER, strict: false };
    dialog = open();
    expect(dialog.getByText("None of these learns from what it reads.")).toBeTruthy();
    expect(dialog.getByRole("link", link).getAttribute("href")).toBe("https://openrouter.ai/settings/privacy");
  });

  it("only has the free ones on a server that can't keep a key", () => {
    choices = { ...choicesWith(), connect_at: null };
    open();
    expect(options()).toHaveLength(3);
    expect(screen.queryByText(/OpenRouter/)).toBeNull();
  });
});

describe("One that takes an account", () => {
  it("says what that is before they go", async () => {
    open();
    fireEvent.click(screen.getByRole("option", { name: /^Claude Sonnet 5.6/ }));
    expect(pick.mutate).not.toHaveBeenCalled();
    const heading = screen.getByRole("heading", { name: "Claude Sonnet 5.6 takes an account at OpenRouter" });
    expect(document.activeElement).toBe(heading);
    expect(screen.getByText(/With this model that's about 4 cents for a letter\./)).toBeTruthy();
    expect(JSON.parse(screen.getByTestId("connect").textContent!)).toEqual({
      connectAt: "https://openrouter.ai/auth", wanted: { kinds: ["writing"], name: SONNET.name, title: SONNET.title },
    });
    fireEvent.click(screen.getByRole("button", { name: "Back to the list" }));
    // Back where they were, ready to look for another one.
    expect(options()).toHaveLength(12);
    expect(screen.getByRole("option", { name: /^Claude Sonnet 5.6/ }).getAttribute("aria-selected")).toBe("true");
    await waitFor(() => expect(document.activeElement).toBe(screen.getByPlaceholderText(/^Find a model/)));
  });

  it("still shows all of them when they come back from one further down", () => {
    open();
    fireEvent.click(screen.getByRole("option", { name: "Show all 12" }));
    fireEvent.click(screen.getByRole("option", { name: /^Model 7/ }));
    fireEvent.click(screen.getByRole("button", { name: "Back to the list" }));
    expect(options()).toHaveLength(3 + 12);
    expect(screen.getByRole("option", { name: /^Model 7/ }).getAttribute("aria-selected")).toBe("true");
  });

  it("says how far a free one goes", () => {
    open();
    fireEvent.click(screen.getByRole("option", { name: /^GLM 5.3/ }));
    expect(screen.getByText(/free there, for up to 50 questions a day\. A letter takes one to three\./)).toBeTruthy();
  });

  it("wants it connected again when the key has stopped working", () => {
    choices = choicesWith({}, { trouble: "disconnected", said: "Connect it again." });
    open();
    fireEvent.click(screen.getByRole("option", { name: /^GLM 5.3/ }));
    expect(screen.getByTestId("connect")).toBeTruthy();
  });
});

describe("The button for it", () => {
  it("isn't there in the demo, nor before we know", () => {
    inDemo.mockReturnValue(true);
    const { container, unmount } = render(<ModelButton kind="agent" />);
    expect(container.innerHTML).toBe("");
    unmount();
    inDemo.mockReturnValue(false);
    choices = undefined;
    expect(render(<ModelChoice kind="writing" legend="Which model?" />).container.innerHTML).toBe("");
  });

  it("says in a form what happens with it", () => {
    choices = choicesWith({ writing: SONNET }, {});
    render(<ModelChoice kind="writing" legend="Which model?" />);
    expect(screen.getByRole("button", { name: "Which model? Claude Sonnet 5.6" })).toBeTruthy();
    expect(screen.getByText("Through your OpenRouter account. A free model takes over when it can't answer.")).toBeTruthy();
  });
});
