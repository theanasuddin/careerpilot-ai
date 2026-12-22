import type { Metadata } from "next";
import { Suspense } from "react";

import { JobCvPage } from "@/components/cv/cv-page";

export const metadata: Metadata = { title: "CV" };

// The page depends on the application's ID, so the route renders per request.
export const instant = false;

async function CvFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <JobCvPage applicationId={id} />;
}

export default function PrintJobCvPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <CvFromParams params={params} />
    </Suspense>
  );
}
