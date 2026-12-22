import type { Metadata } from "next";
import { Suspense } from "react";

import { ApplicationView } from "@/components/applications/application-view";

export const metadata: Metadata = { title: "Application" };

// The page depends on the ID, so the route renders per request instead of from a prerendered
// shell.
export const instant = false;

async function ApplicationFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ApplicationView id={id} />;
}

export default function ApplicationPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <ApplicationFromParams params={params} />
    </Suspense>
  );
}
