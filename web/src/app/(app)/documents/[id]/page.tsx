import type { Metadata } from "next";
import { Suspense } from "react";

import { ReviewView } from "@/components/documents/review-view";

export const metadata: Metadata = { title: "Check your CV" };

// Like a job page, this one depends on its ID, so it renders per request.
export const instant = false;

async function ReviewFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ReviewView id={id} />;
}

export default function DocumentPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <ReviewFromParams params={params} />
    </Suspense>
  );
}
