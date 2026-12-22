import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { changesOf, isOver, refOf, withRun } from "@/lib/agent";

import { getApi, type AgentStart, type Chat, type GoalInput, type ReplyInput, type Run } from "./client";
import { ApiError, call, NETWORK_ERROR_MESSAGE } from "./errors";
import { agentKey, chatKey, jobPagesKey, jobsKey, meKey } from "./keys";
import { scoresChanged } from "./queries";
import { readEvents } from "./stream";

/** Chats this tab hears about as things happen. For the others it asks every other second. */
const followed = new Set<string>();

/** Earlier chats, goals to begin with, and how many questions are left today. */
export function useAgent() {
  return useQuery({
    queryKey: agentKey,
    queryFn: () => call(getApi().GET("/agent")),
    refetchInterval: ({ state }) =>
      state.data?.chats.some((chat) => chat.status === "working" && !followed.has(chat.id)) ? 5_000 : false,
  });
}

/** A goal, the questions that followed it, and what the agent did for each. */
export function useChat(id: string) {
  return useQuery({
    queryKey: chatKey(id),
    queryFn: () => call(getApi().GET("/agent/chats/{chat_id}", { params: { path: { chat_id: id } } })),
    refetchInterval: ({ state }) =>
      state.data?.runs.some((run) => run.status === "working") && !followed.has(id) ? 2_000 : false,
  });
}

/** Shows a run's latest state wherever it's looked at. */
function runChanged(queryClient: QueryClient, run: Run) {
  const known = queryClient.getQueryData<Chat>(chatKey(run.chat_id));
  // The first run gives its chat its ID. With a later one, the chat has more in it than this.
  if (!known && run.id !== run.chat_id) return;
  const chat = withRun(known ?? { id: run.chat_id, runs: [] }, run);
  queryClient.setQueryData(chatKey(chat.id), chat);
  queryClient.setQueryData<AgentStart>(agentKey, (agent) =>
    agent ? { ...agent, chats: [refOf(chat), ...agent.chats.filter(({ id }) => id !== chat.id)] } : agent,
  );
}

function runEnded(queryClient: QueryClient, run: Run) {
  const { list, preferences } = changesOf(run.steps);
  if (preferences) {
    void queryClient.invalidateQueries({ queryKey: meKey });
    scoresChanged(queryClient);
  } else if (list) {
    void queryClient.invalidateQueries({ queryKey: jobsKey });
    void queryClient.invalidateQueries({ queryKey: jobPagesKey });
  }
  void queryClient.invalidateQueries({ queryKey: agentKey });
  // The stream ended before the run did, so from here on the page asks how it's going.
  if (run.status === "working") void queryClient.invalidateQueries({ queryKey: chatKey(run.chat_id) });
}

/**
 * Follows a run to its end and returns its first state. The rest comes in while people look
 * around in the app, because no page holds the stream.
 */
export async function follow(queryClient: QueryClient, answer: Promise<ReadableStream<Uint8Array>>): Promise<Run> {
  const events = readEvents<Run>(await answer);
  const first = await events.next().catch(() => ({ value: undefined }));
  if (!first.value) throw new ApiError(0, "network", NETWORK_ERROR_MESSAGE);
  let run: Run = first.value;
  const id = run.chat_id;
  followed.add(id);
  runChanged(queryClient, run);
  void (async () => {
    try {
      for await (run of events) runChanged(queryClient, run);
    } catch {
      // The connection is gone. The run goes on without it.
    }
    followed.delete(id);
    runEnded(queryClient, run);
  })();
  return run;
}

/** Give the agent a goal, or ask something in a chat. Done as soon as it gets to work. */
export function useAskAgent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: GoalInput) =>
      follow(
        queryClient,
        call<ReadableStream<Uint8Array> | null>(getApi().POST("/agent/runs", { body, parseAs: "stream" })).then(asStream),
      ),
    // It may have begun all the same, when only the answer got lost.
    onError: () => void queryClient.invalidateQueries({ queryKey: agentKey }),
  });
}

/** Say yes or no to what the agent wants to change. */
export function useReplyToAgent(run: Pick<Run, "id" | "chat_id">) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ReplyInput) =>
      follow(
        queryClient,
        call<ReadableStream<Uint8Array> | null>(
          getApi().POST("/agent/runs/{run_id}/reply", {
            params: { path: { run_id: run.id } },
            body,
            parseAs: "stream",
          }),
        ).then(asStream),
      ),
    // Someone may have answered on another device.
    onError: () => void queryClient.invalidateQueries({ queryKey: chatKey(run.chat_id) }),
  });
}

function asStream(body: ReadableStream<Uint8Array> | null): ReadableStream<Uint8Array> {
  if (!body) throw new ApiError(0, "network", NETWORK_ERROR_MESSAGE);
  return body;
}

/** The agent stops after the step it's on. */
export function useStopAgent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (runId: string) =>
      call(getApi().POST("/agent/runs/{run_id}/stop", { params: { path: { run_id: runId } } })),
    onSuccess: (run) => {
      runChanged(queryClient, run);
      if (isOver(run.status)) runEnded(queryClient, run);
    },
  });
}

export function useDeleteChat() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      call(getApi().DELETE("/agent/chats/{chat_id}", { params: { path: { chat_id: id } } })),
    onSuccess: (_, id) => {
      queryClient.setQueryData<AgentStart>(agentKey, (agent) =>
        agent ? { ...agent, chats: agent.chats.filter((chat) => chat.id !== id) } : agent,
      );
      // Its page is still open for a moment, and asking for it again would show an error.
      void queryClient.invalidateQueries({ queryKey: chatKey(id), refetchType: "none" });
    },
  });
}
