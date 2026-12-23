"use client";

import { useEffect } from "react";

import { JOB_BACK_KEY } from "@/components/jobs/back-link";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useClientValue } from "@/components/ui/use-client-value";
import { useApplications } from "@/lib/api/applications";
import { useBestMatches, useMe, usePicks, useProfile } from "@/lib/api/queries";

import { AgentNotice } from "./agent-notice";
import { BestMatches } from "./best-matches";
import { ComingUp } from "./coming-up";
import { DailyPicks } from "./daily-picks";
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
  // What these find comes before the best matches, which would jump down the page.
  const [picks, applications] = [usePicks(), useApplications()];
  const waiting = picks.isPending || applications.isPending;

  useEffect(() => {
    sessionStorage.setItem(JOB_BACK_KEY, "/today");
  }, []);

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
      ) : !me.data || !profile.data || waiting ? (
        <div className="space-y-6">
          <Skeleton className="h-64 rounded-xl" />
          <Skeleton className="h-40 rounded-xl" />
        </div>
      ) : (
        <div className="space-y-8">
          <AgentNotice />
          <SetupChecklist profile={profile.data} preferences={me.data.preferences} />
          <ComingUp />
          <DailyPicks />
          <BestMatches />
          {best.data?.scored ? <RatePrompt /> : null}
        </div>
      )}
    </>
  );
}
