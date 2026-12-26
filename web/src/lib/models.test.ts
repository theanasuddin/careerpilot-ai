import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  aboutPick,
  askingAddress,
  dollars,
  fits,
  nameOf,
  onlyPick,
  ourPickFor,
  priceOf,
  takeAnswer,
  usually,
} from "./models";
import { choicesWith, OFFER, SONNET } from "./models.fixture";

const SHARED = { name: "gpt-oss-120b", title: "gpt-oss-120b", own: false };

describe("What's said of a choice", () => {
  it("names who does it when it's left to us", () => {
    const [writing] = choicesWith().work;
    expect([nameOf(writing!), aboutPick(writing!)]).toEqual(["Automatic", "Qwen 3.8 27B, or gpt-oss-120b when it's busy"]);
    expect(usually([SHARED])).toBe("gpt-oss-120b");
  });

  it("says what happens with the one they picked", () => {
    const [writing, cv] = choicesWith({ writing: SONNET, cv: SHARED }).work;
    expect([nameOf(writing!), aboutPick(writing!)]).toEqual(["Claude Sonnet 5.6", "Through your OpenRouter account"]);
    expect([nameOf(cv!), aboutPick(cv!)]).toEqual(["gpt-oss-120b", "Free, with Qwen 3.8 27B when it's busy"]);
  });

  it("says what we'd use a shared one for", () => {
    expect(ourPickFor(choicesWith(), "qwen3.8-27b")).toBe("Our pick for letters and interview practice");
    expect(ourPickFor(choicesWith(), "gpt-oss-120b")).toBe("Our pick for your CV and the agent");
    expect(ourPickFor(choicesWith(), "another")).toBeNull();
  });

  it("knows the one that could do the rest, too", () => {
    expect(onlyPick(choicesWith())).toBeNull();
    expect(onlyPick(choicesWith({ agent: SONNET }))).toBe(SONNET);
    expect(onlyPick(choicesWith({ agent: SONNET, cv: SHARED }))).toBeNull();
  });
});

describe("Prices", () => {
  it("are for one letter, one CV, one answer or one goal", () => {
    const [sonnet, , , , , , , , , , deepseek, glm] = OFFER.models;
    expect(priceOf(sonnet!, "writing")).toBe("about 4 cents");
    expect(priceOf(sonnet!, "interview")).toBe("under a cent");
    expect(priceOf(deepseek!, "writing")).toBe("under a cent");
    expect(priceOf(glm!, "agent")).toBe("free");
    expect(priceOf({ ...sonnet!, costs: { writing: 0.012 } }, "writing")).toBe("about 1 cent");
    expect(priceOf({ ...sonnet!, costs: { writing: 0.996 } }, "writing")).toBe("about $1.00");
  });

  it("have two decimals when they're in dollars", () => {
    expect([0, 0.004, 0.4213, 12].map(dollars)).toEqual(["$0.00", "under a cent", "$0.42", "$12.00"]);
  });
});

describe("Looking for a model", () => {
  it("goes by all the words, in any order", () => {
    const words = ["Claude Sonnet 5.6", "Anthropic", "anthropic/claude-sonnet-5.6"];
    expect(["sonnet", "5.6 anthropic", "CLAUDE  son"].map((typed) => fits(typed, words))).toEqual([true, true, true]);
    expect(fits("claude opus", words)).toBe(false);
  });
});

describe("Connecting an account", () => {
  const ASK = "https://openrouter.ai/auth";
  beforeEach(() => {
    localStorage.clear();
    vi.useRealTimers();
  });
  const cameBack = (params: Record<string, string>) => takeAnswer(new URLSearchParams(params));

  it("takes a proof along that only this browser can finish", async () => {
    const wanted = { kinds: ["writing" as const], name: SONNET.name, title: SONNET.title };
    const asked = new URL(await askingAddress(ASK, "/applications/1#letter", wanted));

    expect(asked.origin + asked.pathname).toBe(ASK);
    const { state, code_challenge: challenge, ...rest } = Object.fromEntries(asked.searchParams);
    expect(rest).toEqual({
      callback_url: `${window.location.origin}/settings/openrouter`, code_challenge_method: "S256", key_label: "Landswell",
    });
    const answer = cameBack({ code: "abc", state: state! });
    if (answer.code === null) throw new Error("It should have been a yes");
    expect(answer).toMatchObject({ code: "abc", back: "/applications/1#letter", wanted });
    // 43 signs, as PKCE wants it, and the address had only their fingerprint.
    expect(answer.verifier).toMatch(/^[\w-]{43}$/);
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(answer.verifier));
    expect(challenge).toBe(Buffer.from(digest).toString("base64url"));
    expect(asked.toString()).not.toContain(answer.verifier);

    // It works once.
    expect(cameBack({ code: "abc", state: state! }).code).toBeNull();
  });

  it("asks something else every time", async () => {
    const [one, other] = [await askingAddress(ASK, "/"), await askingAddress(ASK, "/")];
    expect(one).not.toBe(other);
  });

  it("goes by nothing that this browser didn't ask for", async () => {
    expect(cameBack({ code: "abc", state: "guessed" })).toEqual({ code: null, back: "/settings#models" });
    await askingAddress(ASK, "/agent");
    expect(cameBack({ code: "abc", state: "guessed" })).toEqual({ code: null, back: "/agent" });
    await askingAddress(ASK, "/agent");
    // They said no: OpenRouter sends them back without a code.
    expect(cameBack({})).toEqual({ code: null, back: "/agent" });
  });

  it("waits for 15 minutes", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    const state = new URL(await askingAddress(ASK, "/agent")).searchParams.get("state")!;
    vi.setSystemTime(Date.now() + 16 * 60_000);
    expect(cameBack({ code: "abc", state }).code).toBeNull();
  });

  it("only ever brings them back to this site", async () => {
    const state = new URL(await askingAddress(ASK, "https://elsewhere.example/")).searchParams.get("state")!;
    expect(cameBack({ code: "abc", state }).back).toBe("/settings#models");
    localStorage.setItem("landswell-connecting", "{not json");
    expect(cameBack({ code: "abc", state }).code).toBeNull();
  });
});
