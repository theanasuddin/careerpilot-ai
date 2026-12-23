"use client";

import { ChartColumn } from "lucide-react";

import { ButtonLink } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useInsights } from "@/lib/api/queries";

import { EmployersCard } from "./employers-card";
import { FinnishCard } from "./finnish-card";
import { ProgressCard } from "./progress-card";
import { AskedSkills, WorthLearning } from "./skill-cards";
import { Tiles } from "./tiles";

function NoProfile() {
  return (
    <EmptyState
      icon={ChartColumn}
      title="Nothing to compare yet"
      action={<ButtonLink href="/documents">Upload your CV</ButtonLink>}
    >
      <p>
        Once your profile has your skills and work history, this page shows what the jobs that fit you
        ask for, and which skill would turn the most of them into strong matches.
      </p>
    </EmptyState>
  );
}

export function InsightsView() {
  const insights = useInsights();
  return (
    <>
      <PageHeader title="Insights" description="What the jobs that fit you ask for, and how far your applications get." />
      {insights.error ? (
        <LoadError error={insights.error} onRetry={() => void insights.refetch()} />
      ) : (
        <div data-wide className="space-y-6">
          {insights.data ? (
            <>
              {insights.data.market ? (
                <div className="space-y-3">
                  <Tiles {...insights.data} />
                  <p className="text-xs leading-relaxed text-fg-muted">
                    Within your reach are the open jobs in your places and your line of work, at your
                    level and in languages you speak. A missing skill doesn&apos;t put a job out of reach.
                  </p>
                </div>
              ) : (
                <NoProfile />
              )}
              <div className="grid gap-6 xl:grid-cols-2">
                {insights.data.market ? (
                  <>
                    <AskedSkills market={insights.data.market} />
                    <WorthLearning market={insights.data.market} />
                    <FinnishCard market={insights.data.market} />
                    <EmployersCard employers={insights.data.market.employers} />
                  </>
                ) : null}
                <ProgressCard progress={insights.data.progress} />
              </div>
            </>
          ) : (
            <>
              <Skeleton className="h-28 rounded-xl" />
              <div className="grid gap-6 xl:grid-cols-2">
                <Skeleton className="h-128 rounded-xl" />
                <Skeleton className="h-128 rounded-xl" />
              </div>
            </>
          )}
        </div>
      )}
    </>
  );
}
