import type { Metadata } from "next";
import { Suspense } from "react";

import { InterviewView } from "@/components/interviews/interview-view";

export const metadata: Metadata = { title: "Interview" };

// The page depends on the application's ID, so the route renders per request.
export const instant = false;

async function InterviewFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <InterviewView applicationId={id} />;
}

export default function InterviewPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <InterviewFromParams params={params} />
    </Suspense>
  );
}
