import type { Metadata } from "next";
import { Suspense } from "react";

import { JobDetail } from "@/components/jobs/job-detail";

export const metadata: Metadata = { title: "Job" };

// Each job page depends on its ID, and the sidebar reads the path, so the route renders per
// request instead of from a prerendered shell.
export const instant = false;

async function JobFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <JobDetail id={Number(id)} />;
}

export default function JobPage({ params }: { params: Promise<{ id: string }> }) {
  // The job ID is only known per request, so it's read inside a Suspense boundary.
  return (
    <Suspense>
      <JobFromParams params={params} />
    </Suspense>
  );
}
