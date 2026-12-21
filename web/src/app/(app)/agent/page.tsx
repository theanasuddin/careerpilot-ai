import { Bot } from "lucide-react";
import type { Metadata } from "next";

import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Agent" };

export default function AgentPage() {
  return (
    <>
      <PageHeader title="Agent" description="Ask CareerPilot to search, explain a match or draft a letter." />
      <EmptyState icon={Bot} title="The agent isn't switched on yet">
        <p>
          You&apos;ll be able to ask things like &quot;find remote data jobs posted this week&quot; or
          &quot;why did this one score 64?&quot;. It shows each step it takes, and it asks before it
          changes anything of yours.
        </p>
      </EmptyState>
    </>
  );
}
