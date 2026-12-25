import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it } from "vitest";

import { followRun } from "./agent";
import type { AgentStart, Chat, Run } from "./client";
import {
  agentKey,
  applicationKey,
  applicationsKey,
  chatKey,
  cvKey,
  jobListKey,
  meKey,
  preparationKey,
  textsKey,
} from "./keys";

let queryClient: QueryClient;
beforeEach(() => {
  queryClient = new QueryClient();
  queryClient.setQueryData<AgentStart>(agentKey, { chats: [], suggestions: [], runs_left: 10, runs_a_day: 10 });
  for (const key of Object.values(OTHERS)) queryClient.setQueryData(key, {});
});

const OTHERS = {
  jobs: jobListKey,
  me: meKey,
  board: applicationsKey,
  application: applicationKey("a7"),
  letter: textsKey("a7"),
  cv: cvKey("a7"),
  questions: preparationKey("a7"),
};

function run(changes: Partial<Run> = {}): Run {
  return {
    id: "one",
    chat_id: "one",
    scheduled: false,
    goal: "Find data jobs",
    status: "working",
    stopping: false,
    steps: [],
    answer: null,
    cut_short: null,
    retry_at: null,
    models: [],
    tokens: 0,
    cached_tokens: 0,
    milliseconds: 0,
    created_at: "2026-12-22T10:00:00Z",
    finished_at: null,
    ...changes,
  };
}

function step(kind: Run["steps"][number]["kind"], status: Run["steps"][number]["status"] = "done") {
  return {
    position: 1,
    kind,
    title: "",
    why: null,
    found: null,
    status,
    jobs: [],
    proposal: null,
    comment: null,
    link: null,
    model: null,
    tokens: 0,
    milliseconds: 0,
  };
}

/** The API's side of the connection. */
function connection() {
  let side!: ReadableStreamDefaultController<Uint8Array>;
  const stream = new ReadableStream<Uint8Array>({ start: (controller) => void (side = controller) });
  return {
    stream: Promise.resolve(stream),
    says: (state: Run) => side.enqueue(new TextEncoder().encode(`data: ${JSON.stringify(state)}\n\n`)),
    ends: () => side.close(),
    breaks: () => side.error(new TypeError("network error")),
  };
}

/** Long enough for everything that has arrived to be read. */
const settled = () => new Promise((resolve) => setTimeout(resolve, 5));
const isOld = (key: readonly unknown[]) => queryClient.getQueryState(key)?.isInvalidated;
const chat = () => queryClient.getQueryData<Chat>(chatKey("one"));

describe("follow", () => {
  it("is done with the first state, and shows the others as they come", async () => {
    const api = connection();
    api.says(run());
    expect(await followRun(queryClient, api.stream)).toEqual(run());
    expect(chat()).toEqual({ id: "one", runs: [run()] });
    expect(queryClient.getQueryData<AgentStart>(agentKey)?.chats).toMatchObject([
      { id: "one", goal: "Find data jobs", status: "working", questions: 1 },
    ]);

    const next = run({ steps: [step("search_jobs", "working")] });
    api.says(next);
    await settled();
    expect(chat()?.runs).toEqual([next]);

    api.says(run({ status: "done", tokens: 900 }));
    api.ends();
    await settled();
    expect(queryClient.getQueryData<AgentStart>(agentKey)?.chats).toMatchObject([{ status: "done", tokens: 900 }]);
    // How many questions are left is for the API to say.
    expect(isOld(agentKey)).toBe(true);
    expect([isOld(chatKey("one")), isOld(jobListKey), isOld(meKey)]).toEqual([false, false, false]);
  });

  it.each([
    ["search_jobs", []],
    ["save_jobs", ["jobs", "board", "application"]],
    ["update_application", ["jobs", "board", "application", "questions"]],
    ["draft_cover_letter", ["jobs", "board", "application", "letter"]],
    ["suggest_cv_changes", ["jobs", "board", "application", "cv"]],
    ["prepare_interview", ["jobs", "board", "application", "questions"]],
    ["change_preferences", ["jobs", "me"]],
  ] as const)("looks again at what %s changed, as soon as it's done", async (kind, changed) => {
    const old = () =>
      Object.entries(OTHERS)
        .filter(([, key]) => isOld(key))
        .map(([name]) => name);
    const api = connection();
    api.says(run({ steps: [step(kind, "working")] }));
    await followRun(queryClient, api.stream);
    expect(old()).toEqual([]);
    api.says(run({ steps: [step(kind)] }));
    await settled();
    expect(old().sort()).toEqual([...changed].sort());

    // Once is enough.
    for (const key of Object.values(OTHERS)) queryClient.setQueryData(key, {});
    api.says(run({ status: "done", steps: [step(kind)] }));
    api.ends();
    await settled();
    expect(old()).toEqual([]);
  });

  it("asks how a run is going when the connection breaks", async () => {
    const api = connection();
    api.says(run());
    await followRun(queryClient, api.stream);
    api.breaks();
    await settled();
    expect(chat()?.runs).toEqual([run()]);
    expect(isOld(chatKey("one"))).toBe(true);
  });

  it("puts a later question behind the ones before it", async () => {
    const [first, second] = [run({ status: "done" }), run({ id: "two", goal: "Why?" })];
    queryClient.setQueryData<Chat>(chatKey("one"), { id: "one", runs: [first] });
    const api = connection();
    api.says(second);
    await followRun(queryClient, api.stream);
    expect(chat()?.runs).toEqual([first, second]);
    api.ends();
    await settled();
  });

  it("doesn't take one question for the whole chat", async () => {
    const api = connection();
    api.says(run({ id: "two" }));
    await followRun(queryClient, api.stream);
    expect(chat()).toBeUndefined();
    api.ends();
    await settled();
  });

  it("fails when nothing comes at all", async () => {
    const api = connection();
    api.ends();
    await expect(followRun(queryClient, api.stream)).rejects.toMatchObject({ status: 0, code: "network" });
  });
});
