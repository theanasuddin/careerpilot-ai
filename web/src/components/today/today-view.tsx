"use client";

import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useClientValue } from "@/components/ui/use-client-value";
import { useBestMatches, useMe, useProfile } from "@/lib/api/queries";

import { BestMatches } from "./best-matches";
import { RatePrompt } from "./rate-prompt";
import { SetupChecklist } from "./setup-checklist";

function todayLabel(): string {
  return new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
}

export function TodayView() {
  const me = useMe();
  const profile = useProfile();
  const best = useBestMatches();
  const date = useClientValue(todayLabel, "");
  const firstName = profile.data?.full_name?.trim().split(/\s+/)[0];
  const error = me.error ?? profile.error;

  return (
    <>
      <PageHeader
        title={firstName ? `Hi, ${firstName}` : "Today"}
        description={<span className="inline-block min-h-5">{date}</span>}
      />
      {error ? (
        <LoadError
          error={error}
          onRetry={() => {
            void me.refetch();
            void profile.refetch();
          }}
        />
      ) : !me.data || !profile.data ? (
        <div className="space-y-6">
          <Skeleton className="h-64 rounded-xl" />
          <Skeleton className="h-40 rounded-xl" />
        </div>
      ) : (
        <div className="space-y-8">
          <SetupChecklist profile={profile.data} preferences={me.data.preferences} />
          <BestMatches />
          {best.data?.scored ? <RatePrompt /> : null}
        </div>
      )}
    </>
  );
}
