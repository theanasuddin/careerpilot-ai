import type { Metadata } from "next";
import { Suspense } from "react";

import { PracticeView } from "@/components/interviews/practice-view";

export const metadata: Metadata = { title: "Practice" };

// The page depends on the application's ID, so the route renders per request.
export const instant = false;

async function PracticeFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <PracticeView applicationId={id} />;
}

export default function PracticePage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <PracticeFromParams params={params} />
    </Suspense>
  );
}
