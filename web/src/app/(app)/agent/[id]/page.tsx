import type { Metadata } from "next";
import { Suspense } from "react";

import { ChatView } from "@/components/agent/chat-view";

export const metadata: Metadata = { title: "Agent" };

// Like a job page, this one depends on its ID, so it renders per request.
export const instant = false;

async function ChatFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ChatView id={id} />;
}

export default function ChatPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <ChatFromParams params={params} />
    </Suspense>
  );
}
