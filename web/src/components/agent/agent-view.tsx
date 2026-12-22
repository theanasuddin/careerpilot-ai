"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTransition } from "react";

import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { PulseDot } from "@/components/ui/pulse-dot";
import { Skeleton } from "@/components/ui/skeleton";
import { countOf, STATUS_WORDS } from "@/lib/agent";
import { useAgent, useAskAgent } from "@/lib/api/agent";
import type { ChatRef } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { minutesAgoLabel } from "@/lib/jobs";

import { DeleteChat } from "./delete-chat";
import { GoalBox } from "./goal-box";

function ChatRow({ chat }: { chat: ChatRef }) {
  const busy = chat.status === "working" || chat.status === "waiting";
  const facts = [
    minutesAgoLabel(chat.updated_at),
    chat.questions > 1 ? countOf(chat.questions, "question") : null,
    chat.tokens ? countOf(chat.tokens, "token") : null,
  ].filter(Boolean);
  return (
    <li className="group relative flex items-start gap-4 rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5">
      <div className="min-w-0 flex-1 space-y-1">
        <h3 className="font-semibold leading-snug text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
          <Link href={`/agent/${chat.id}`} className="line-clamp-2 after:absolute after:inset-0 after:rounded-xl">
            {chat.goal}
          </Link>
        </h3>
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-fg-muted">
          {chat.status === "done" ? null : (
            <span className={cn("inline-flex items-center gap-2 font-medium", busy && "text-fg")}>
              {chat.status === "working" ? <PulseDot /> : null}
              {chat.status === "waiting" ? <span className="size-2 rounded-full bg-hue" aria-hidden="true" /> : null}
              {STATUS_WORDS[chat.status]}
            </span>
          )}
          <span className="inline-block first-letter:uppercase">{facts.join(", ")}</span>
        </p>
      </div>
      {chat.status === "working" ? null : <DeleteChat chat={chat} className="relative z-10 -mr-1.5 -mt-0.5" />}
    </li>
  );
}

export function AgentView() {
  const { data: agent, isPending, error, refetch } = useAgent();
  const ask = useAskAgent();
  const router = useRouter();
  const [opening, startOpening] = useTransition();
  const starting = ask.isPending || opening;

  async function start(goal: string): Promise<boolean> {
    try {
      const run = await ask.mutateAsync({ goal });
      startOpening(() => router.push(`/agent/${run.chat_id}`));
      return true;
    } catch {
      return false;
    }
  }

  return (
    <>
      <PageHeader
        title="Agent"
        description="Give it a goal and watch every step it takes. It asks before it changes anything of yours, and it can't send anything to anyone."
      />
      <div className="space-y-10">
        <div className="space-y-8">
          <GoalBox
            label="What should the agent do?"
            placeholder="Find data jobs in Helsinki that don't need Finnish, and shortlist the three that fit me best"
            button={starting ? "Starting" : "Start"}
            pending={starting}
            error={ask.error}
            framed
            onSend={start}
          />
          {agent ? (
            <section aria-labelledby="ideas" className="space-y-3">
              <h2 id="ideas" className="text-sm text-fg-muted">
                Or start with one of these
              </h2>
              <ul className="grid gap-2 sm:grid-cols-2">
                {agent.suggestions.map((goal) => (
                  <li key={goal}>
                    <button
                      type="button"
                      disabled={starting || !agent.runs_left}
                      onClick={() => void start(goal)}
                      className="group flex h-full w-full items-start justify-between gap-3 rounded-xl bg-surface/50 px-4 py-3 text-left text-sm leading-relaxed text-fg ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 disabled:pointer-events-none disabled:opacity-50"
                    >
                      {goal}
                      <ArrowRight
                        className="mt-1 size-3.5 shrink-0 text-fg-muted transition-transform group-hover:translate-x-0.5 group-hover:text-accent-text"
                        aria-hidden="true"
                      />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </div>

        {isPending ? (
          <Skeleton className="h-40 rounded-xl" />
        ) : error ? (
          <LoadError error={error} onRetry={() => void refetch()} />
        ) : (
          <section aria-labelledby="earlier" className="space-y-3">
            <h2 id="earlier" className="text-lg font-semibold text-fg">
              Earlier
            </h2>
            {agent.chats.length ? (
              <ul className="space-y-3">
                {agent.chats.map((chat) => (
                  <ChatRow key={chat.id} chat={chat} />
                ))}
              </ul>
            ) : (
              <p className="text-sm text-fg-muted">
                Nothing yet. Your questions stay here, with every step the agent took and what it answered.
              </p>
            )}
          </section>
        )}
      </div>
    </>
  );
}
