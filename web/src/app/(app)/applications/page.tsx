import { SquareKanban } from "lucide-react";
import type { Metadata } from "next";

import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Applications" };

export default function ApplicationsPage() {
  return (
    <>
      <PageHeader title="Applications" description="Every job you're working on, from saved to offer." />
      <EmptyState icon={SquareKanban} title="No applications yet">
        <p>
          When you save a job, it lands here. You can move it along as you apply, interview and hear
          back, and set a reminder for the deadline.
        </p>
      </EmptyState>
    </>
  );
}
