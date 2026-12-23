"use client";

import { PageError } from "@/components/ui/page-error";

/** The menu stays, and the other pages are one click away. */
export default function AppError({ error }: { error: unknown }) {
  return <PageError error={error} />;
}
