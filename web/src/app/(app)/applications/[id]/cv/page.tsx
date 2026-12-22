import type { Metadata } from "next";
import { Suspense } from "react";

import { CvView } from "@/components/cv/cv-view";

export const metadata: Metadata = { title: "CV for a job" };

// The page depends on the application's ID, so the route renders per request.
export const instant = false;

async function CvFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <CvView applicationId={id} />;
}

export default function CvForJobPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <CvFromParams params={params} />
    </Suspense>
  );
}
