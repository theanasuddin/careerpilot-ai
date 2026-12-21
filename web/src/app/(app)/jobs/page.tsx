import { Briefcase } from "lucide-react";
import type { Metadata } from "next";

import { ButtonLink } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Jobs" };

export default function JobsPage() {
  return (
    <>
      <PageHeader title="Jobs" description="Openings from employers' job feeds, scored against your CV." />
      <EmptyState
        icon={Briefcase}
        title="No jobs yet"
        action={
          <ButtonLink href="/settings#preferences" variant="secondary" size="sm">
            Set what you&apos;re looking for
          </ButtonLink>
        }
      >
        <p>
          Jobs will be listed here, newest first, once CareerPilot starts reading job feeds. You&apos;ll
          also be able to paste in any job ad you find.
        </p>
        <p>Your job preferences decide which openings come through, so it helps to set them now.</p>
      </EmptyState>
    </>
  );
}
