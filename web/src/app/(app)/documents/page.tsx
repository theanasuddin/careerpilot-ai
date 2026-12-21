import { FileText } from "lucide-react";
import type { Metadata } from "next";

import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Documents" };

export default function DocumentsPage() {
  return (
    <>
      <PageHeader title="Documents" description="Your CV and the cover letters you write here." />
      <EmptyState icon={FileText} title="No documents yet">
        <p>
          CV upload is the next feature on the way. CareerPilot will read your skills and experience
          from it, and you&apos;ll be able to correct what it finds.
        </p>
      </EmptyState>
    </>
  );
}
