import { ChartColumn } from "lucide-react";
import type { Metadata } from "next";

import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Insights" };

export default function InsightsPage() {
  return (
    <>
      <PageHeader title="Insights" description="What the jobs you want ask for, and how your search is going." />
      <EmptyState icon={ChartColumn} title="Nothing to show yet">
        <p>
          Once you have matches and applications, this page shows the skills that come up most in jobs
          you like, the gaps worth closing, and how your applications are moving.
        </p>
      </EmptyState>
    </>
  );
}
