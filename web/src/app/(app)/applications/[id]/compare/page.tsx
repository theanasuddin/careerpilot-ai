import type { Metadata } from "next";
import { Suspense } from "react";

import { CompareView } from "@/components/letters/compare-view";

export const metadata: Metadata = { title: "Two drafts" };

// The page depends on the application's ID, so the route renders per request.
export const instant = false;

async function CompareFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <CompareView applicationId={id} />;
}

export default function ComparePage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <CompareFromParams params={params} />
    </Suspense>
  );
}
