// Made-up choices for the tests of everything that has to do with models.
import type { ModelAccount, ModelChoices, Offer, OfferedModel, WorkKind } from "@/lib/api/client";

const QWEN = { name: "qwen3.8-27b", title: "Qwen 3.8 27B" };
const GPT = { name: "gpt-oss-120b", title: "gpt-oss-120b" };

type Picked = ModelChoices["work"][number]["picked"];

export const SONNET = { name: "anthropic/claude-sonnet-5.6", title: "Claude Sonnet 5.6", own: true };

export function choicesWith(
  picked: Partial<Record<WorkKind, Picked>> = {},
  account: Partial<ModelAccount> | null = null,
): ModelChoices {
  const work = (kind: WorkKind, usual: ModelChoices["work"][number]["usual"]) => ({
    kind, picked: picked[kind] ?? null, usual,
  });
  return {
    work: [work("writing", [QWEN, GPT]), work("cv", [GPT, QWEN]), work("interview", [QWEN, GPT]), work("agent", [GPT, QWEN])],
    account: account && {
      connected_at: "2026-12-26T08:00:00Z", page: "https://openrouter.ai/keys/abc", trouble: null, said: null, ...account,
    },
    connect_at: "https://openrouter.ai/auth",
  };
}

const model = (name: string, title: string, maker: string, strength: number | null, letter: number): OfferedModel => ({
  name, title, maker, strength, free: letter === 0, to_read: letter, to_write: letter,
  costs: { writing: letter, cv: letter, interview: letter / 5, agent: letter * 2 },
});

export const OFFER: Offer = {
  models: [
    model(SONNET.name, SONNET.title, "Anthropic", 59, 0.042),
    ...Array.from({ length: 9 }, (_, at) => model(`maker/model-${at}`, `Model ${at}`, "Some Maker", 50 - at, 0.02)),
    model("deepseek/deepseek-v4.1-flash", "DeepSeek V4.1 Flash", "DeepSeek", 40, 0.003),
    model("z-ai/glm-5.3:free", "GLM 5.3", "Z.ai", null, 0),
  ],
  strongest: SONNET.name,
  best_for_its_price: "deepseek/deepseek-v4.1-flash",
  best_free: "z-ai/glm-5.3:free",
  strict: true,
};
