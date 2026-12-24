"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { JOB_BACK_KEY } from "@/components/jobs/back-link";
import { ButtonLink } from "@/components/ui/button";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import { isOver, nextHint, titleOf } from "@/lib/agent";
import { useAskAgent, useChat } from "@/lib/api/agent";

import { DeleteChat } from "./delete-chat";
import { GoalBox } from "./goal-box";
import { RunView } from "./run-view";

/** A goal and everything that followed: steps, answers, and more questions. */
export function ChatView({ id }: { id: string }) {
  const { data: chat, isPending, error, refetch } = useChat(id);
  const ask = useAskAgent();
  const router = useRouter();
  const inDemo = useInDemo();
  const latest = chat?.runs.at(-1);

  useEffect(() => {
    sessionStorage.setItem(JOB_BACK_KEY, `/agent/${id}`);
  }, [id]);

  const askHere = (goal: string) =>
    ask.mutateAsync({ goal, chat_id: id }).then(
      () => true,
      () => false,
    );

  return (
    <article className="space-y-8">
      <div className="flex min-h-8 items-center justify-between gap-4">
        <Link
          href="/agent"
          className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
        >
          <ArrowLeft className="size-4" aria-hidden="true" />
          All chats
        </Link>
        {chat && latest && latest.status !== "working" ? (
          <DeleteChat chat={{ ...chat.runs[0]!, id }} onDeleted={() => router.push("/agent")} />
        ) : null}
      </div>

      {isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <>
          <title>{`${titleOf(chat.runs[0]!)} | CareerPilot`}</title>
          <h1 className="sr-only">Chat with the agent</h1>
          <div className="space-y-14">
            {chat.runs.map((run, index) => (
              <RunView
                key={run.id}
                run={run}
                first={index === 0}
                last={run === latest}
                asking={ask.isPending}
                onAskAgain={() => void askHere(run.goal)}
              />
            ))}
          </div>
          {!latest || !isOver(latest.status) ? null : inDemo ? (
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl bg-surface/50 px-4 py-3 ring-1 ring-line">
              <p className="text-sm text-fg-muted">With an account, you could go on asking here.</p>
              <ButtonLink href="/agent" variant="secondary" size="sm">
                Pick another goal
              </ButtonLink>
            </div>
          ) : (
            <GoalBox
              label="Ask about this, or give it the next goal"
              placeholder={nextHint(latest.steps)}
              button="Send"
              pending={ask.isPending}
              error={ask.error}
              onSend={askHere}
            />
          )}
        </>
      )}
    </article>
  );
}
