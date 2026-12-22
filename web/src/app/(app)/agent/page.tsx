import type { Metadata } from "next";

import { AgentView } from "@/components/agent/agent-view";

export const metadata: Metadata = { title: "Agent" };

export default function AgentPage() {
  return <AgentView />;
}
