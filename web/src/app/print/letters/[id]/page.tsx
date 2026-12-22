import type { Metadata } from "next";
import { Suspense } from "react";

import { LetterPage } from "@/components/letters/letter-page";

export const metadata: Metadata = { title: "Cover letter" };

// The page depends on the application's ID, so the route renders per request.
export const instant = false;

async function LetterFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <LetterPage applicationId={id} />;
}

export default function PrintLetterPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <LetterFromParams params={params} />
    </Suspense>
  );
}
