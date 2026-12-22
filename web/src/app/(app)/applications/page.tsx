import type { Metadata } from "next";
import { Suspense } from "react";

import { ApplicationsView } from "@/components/applications/applications-view";

export const metadata: Metadata = { title: "Applications" };

export default function ApplicationsPage() {
  // The view reads the address bar, which needs a Suspense boundary.
  return (
    <Suspense>
      <ApplicationsView />
    </Suspense>
  );
}
