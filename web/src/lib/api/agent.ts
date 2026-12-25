import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { isOver, justDone, refOf, withRun } from "@/lib/agent";

import { getApi, type AgentStart, type Chat, type GoalInput, type ReplyInput, type Run, type RunStep } from "./client";
import { call } from "./errors";
import { follow, isFollowed } from "./follow";
import {
  agentKey,
  allTextsKey,
  applicationPagesKey,
  applicationsKey,
  bestMatchesKey,
  chatKey,
  cvsKey,
  jobPagesKey,
  jobsKey,
  meKey,
  picksKey,
  preparationsKey,
  ratingReportKey,
} from "./keys";

const lists = [applicationsKey, applicationPagesKey, jobsKey, jobPagesKey];

/** What's out of date once a step of this kind is done. A letter puts its job on the board, and so
 * do the questions for an interview. */
const CHANGED: Partial<Record<RunStep["kind"], readonly (readonly string[])[]>> = {
  // A link to a job board brings in all of its jobs.
  open_link: [jobsKey],
  add_job: lists,
  save_jobs: lists,
  update_application: [...lists, preparationsKey],
  draft_cover_letter: [...lists, allTextsKey],
  suggest_cv_changes: [...lists, cvsKey],
  prepare_interview: [...lists, preparationsKey],
  change_preferences: [meKey, jobsKey, jobPagesKey, ratingReportKey],
};

/** Earlier chats, goals to begin with, and how many questions are left today. */
export function useAgent() {
  return useQuery({
    queryKey: agentKey,
    queryFn: () => call(getApi().GET("/agent")),
    refetchInterval: ({ state }) =>
      state.data?.chats.some((chat) => chat.status === "working" && !isFollowed(chat.id)) ? 5_000 : false,
  });
}

/** A goal, the questions that followed it, and what the agent did for each. */
export function useChat(id: string) {
  return useQuery({
    queryKey: chatKey(id),
    queryFn: () => call(getApi().GET("/agent/chats/{chat_id}", { params: { path: { chat_id: id } } })),
    refetchInterval: ({ state }) =>
      state.data?.runs.some((run) => run.status === "working") && !isFollowed(id) ? 2_000 : false,
  });
}

/** Shows a run's latest state wherever it's looked at, and what it has just done. */
function runChanged(queryClient: QueryClient, run: Run) {
  const known = queryClient.getQueryData<Chat>(chatKey(run.chat_id));
  const before = known?.runs.find(({ id }) => id === run.id);
  for (const key of new Set(justDone(before, run).flatMap(({ kind }) => CHANGED[kind] ?? []))) {
    void queryClient.invalidateQueries({ queryKey: key });
  }
  // The first run gives its chat its ID. With a later one, the chat has more in it than this.
  if (!known && run.id !== run.chat_id) return;
  const chat = withRun(known ?? { id: run.chat_id, runs: [] }, run);
  queryClient.setQueryData(chatKey(chat.id), chat);
  queryClient.setQueryData<AgentStart>(agentKey, (agent) =>
    agent ? { ...agent, chats: [refOf(chat), ...agent.chats.filter(({ id }) => id !== chat.id)] } : agent,
  );
}

function runEnded(queryClient: QueryClient, run: Run) {
  void queryClient.invalidateQueries({ queryKey: agentKey });
  // The stream ended before the run did, so from here on the page asks how it's going.
  if (run.status === "working") void queryClient.invalidateQueries({ queryKey: chatKey(run.chat_id) });
}

/** Shows what a run does as it happens, and returns its first state. */
export function followRun(queryClient: QueryClient, answer: Promise<ReadableStream<Uint8Array> | null>): Promise<Run> {
  return follow<Run>(answer, {
    idOf: (run) => run.chat_id,
    onState: (run) => runChanged(queryClient, run),
    onEnd: (run) => runEnded(queryClient, run),
  });
}

/** Give the agent a goal, or ask something in a chat. Done as soon as it gets to work. */
export function useAskAgent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: GoalInput) =>
      followRun(queryClient, call<ReadableStream | null>(getApi().POST("/agent/runs", { body, parseAs: "stream" }))),
    // It may have begun all the same, when only the answer got lost.
    onError: () => void queryClient.invalidateQueries({ queryKey: agentKey }),
  });
}

/** Say yes or no to what the agent wants to change. */
export function useReplyToAgent(run: Pick<Run, "id" | "chat_id">) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ReplyInput) =>
      followRun(
        queryClient,
        call<ReadableStream | null>(
          getApi().POST("/agent/runs/{run_id}/reply", {
            params: { path: { run_id: run.id } },
            body,
            parseAs: "stream",
          }),
        ),
      ),
    // Someone may have answered on another device.
    onError: () => void queryClient.invalidateQueries({ queryKey: chatKey(run.chat_id) }),
  });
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
      // It may have been today's picks, which go back among the best matches.
      void queryClient.invalidateQueries({ queryKey: picksKey });
      void queryClient.invalidateQueries({ queryKey: bestMatchesKey });
    },
  });
}
