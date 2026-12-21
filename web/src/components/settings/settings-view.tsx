"use client";

import { useEffect } from "react";

import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useMe } from "@/lib/api/queries";

import { AccountSection } from "./account-section";
import { AppearanceSection } from "./appearance-section";
import { PreferencesForm } from "./preferences-form";
import { ProfileForm } from "./profile-form";

const SECTIONS = [
  { id: "profile", label: "Profile" },
  { id: "preferences", label: "Job preferences" },
  { id: "appearance", label: "Appearance" },
  { id: "account", label: "Account" },
];

export function SettingsView() {
  const { data: me, isPending, error, refetch } = useMe();

  // The sections render after the data arrives, which is too late for the browser's own
  // jump to #preferences. Do it once they exist.
  useEffect(() => {
    if (!me || !window.location.hash) return;
    document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, [me]);

  return (
    <>
      <PageHeader title="Settings" description="Your profile, the jobs you want, and how CareerPilot looks." />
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
          <Skeleton className="h-96 rounded-xl" />
          <Skeleton className="h-[28rem] rounded-xl" />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <div className="space-y-8">
          <ProfileForm profile={me.profile} />
          <PreferencesForm preferences={me.preferences} />
          <AppearanceSection />
          <AccountSection email={me.email} />
        </div>
      )}
    </>
  );
}
