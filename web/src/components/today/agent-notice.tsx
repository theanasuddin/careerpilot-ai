"use client";

import { ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { PulseDot } from "@/components/ui/pulse-dot";
import { titleOf } from "@/lib/agent";
import { useAgent } from "@/lib/api/agent";

/** Says that the agent is at work, or that it can't go on without a yes or no. */
export function AgentNotice() {
  const { data: agent } = useAgent();
  const chat =
    agent?.chats.find(({ status }) => status === "waiting") ?? agent?.chats.find(({ status }) => status === "working");
  if (!chat) return null;
  const waiting = chat.status === "waiting";
  return (
    <Card aria-labelledby="agent-notice" className="flex flex-col gap-4 sm:flex-row sm:items-center sm:gap-8">
      <div className="min-w-0 flex-1 space-y-1">
        <h2 id="agent-notice" className="flex items-center gap-2.5 text-lg font-semibold leading-tight text-fg">
          {waiting ? (
            <span className="size-2 shrink-0 rounded-full bg-hue" aria-hidden="true" />
          ) : (
            <PulseDot className="relative size-2 shrink-0" />
          )}
          {waiting ? "The agent is waiting for your answer" : "The agent is at work"}
        </h2>
        <p className="line-clamp-2 text-sm text-fg-muted [overflow-wrap:anywhere]">{titleOf(chat)}</p>
      </div>
      <ButtonLink href={`/agent/${chat.id}`} variant={waiting ? "primary" : "secondary"}>
        {waiting ? "See what it asks" : "Watch it"}
      </ButtonLink>
    </Card>
  );
}
