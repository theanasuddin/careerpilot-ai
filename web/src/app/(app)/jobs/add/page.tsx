import type { Metadata } from "next";
import { Suspense } from "react";

import { AddJobView } from "@/components/jobs/add/add-job-view";

export const metadata: Metadata = { title: "Add a job" };

export default function AddJobPage() {
  // The view reads what was shared with it from the address bar, which needs a Suspense boundary.
  return (
    <Suspense>
      <AddJobView />
    </Suspense>
  );
}
