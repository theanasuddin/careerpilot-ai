import type { Metadata } from "next";
import { Suspense } from "react";

import { DesignView } from "@/components/design/design-view";

export const metadata: Metadata = { title: "Design of your documents" };

export default function DesignPage() {
  // The view reads from the address bar whose documents to show, which needs a Suspense boundary.
  return (
    <Suspense>
      <DesignView />
    </Suspense>
  );
}
