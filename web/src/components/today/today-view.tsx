"use client";

import { Inbox } from "lucide-react";

import { EmptyState } from "@/components/ui/empty-state";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useClientValue } from "@/components/ui/use-client-value";
import { useMe } from "@/lib/api/queries";

import { SetupChecklist } from "./setup-checklist";

function todayLabel(): string {
  return new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
}

export function TodayView() {
  const { data: me, isPending, error, refetch } = useMe();
  const date = useClientValue(todayLabel, "");
  const firstName = me?.profile.full_name?.trim().split(/\s+/)[0];

  return (
    <>
      <PageHeader
        title={firstName ? `Hi, ${firstName}` : "Today"}
        description={<span className="inline-block min-h-5">{date}</span>}
      />
      {isPending ? (
        <div className="space-y-6">
          <Skeleton className="h-64 rounded-xl" />
          <Skeleton className="h-40 rounded-xl" />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <div className="space-y-6">
          <SetupChecklist me={me} />
          <EmptyState icon={Inbox} title="No matches yet">
            <p>
              Each morning this page will list your best new matches, jobs closing soon and anything
              the agent did overnight.
            </p>
          </EmptyState>
        </div>
      )}
    </>
  );
}
