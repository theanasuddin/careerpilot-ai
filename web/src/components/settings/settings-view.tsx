"use client";

import { useInDemo } from "@/components/demo/use-in-demo";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useScrollToHash } from "@/components/ui/use-scroll-to-hash";
import { useMe } from "@/lib/api/queries";

import { AccountSection } from "./account-section";
import { AppearanceSection } from "./appearance-section";
import { DataSection } from "./data-section";
import { EmailsSection } from "./emails-section";
import { EmployersSection } from "./employers-section";
import { LimitsSection } from "./limits-section";
import { ModelsSection } from "./models-section";
import { PreferencesForm } from "./preferences-form";
import { ScoringForm } from "./scoring-form";

const SECTIONS = [
  { id: "preferences", label: "Job preferences" },
  { id: "scoring", label: "Scores" },
  { id: "employers", label: "Employers" },
  { id: "emails", label: "Emails" },
  { id: "appearance", label: "Appearance" },
  { id: "models", label: "Models" },
  { id: "limits", label: "Daily limits" },
  { id: "account", label: "Account" },
  { id: "data", label: "Your data" },
];

export function SettingsView() {
  const { data: me, isPending, error, refetch } = useMe();
  const inDemo = useInDemo();
  useScrollToHash(me !== undefined);

  return (
    <>
      <PageHeader title="Settings" description="The jobs you want, how they're scored, and how you hear about them." />
      <nav aria-label="Settings sections" className="mb-8 flex flex-wrap gap-2">
        {SECTIONS.map((section) => (
          <a
            key={section.id}
            href={`#${section.id}`}
            className="rounded-full bg-surface px-3 py-1 text-sm text-fg-muted ring-1 ring-inset ring-line transition-colors hover:text-fg hover:ring-hue"
          >
            {section.label}
          </a>
        ))}
      </nav>
      {isPending ? (
        <div className="space-y-8">
          <Skeleton className="h-[28rem] rounded-xl" />
          <Skeleton className="h-40 rounded-xl" />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <div className="space-y-8">
          <PreferencesForm preferences={me.preferences} />
          <ScoringForm scoring={me.scoring} />
          <EmployersSection inDemo={inDemo} />
          <EmailsSection inDemo={inDemo} />
          <AppearanceSection />
          <ModelsSection inDemo={inDemo} />
          <LimitsSection inDemo={inDemo} />
          <AccountSection email={me.email} inDemo={inDemo} />
          <DataSection inDemo={inDemo} />
        </div>
      )}
    </>
  );
}
