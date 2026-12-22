import type { Metadata } from "next";

import { ProfileCvPage } from "@/components/cv/cv-page";

export const metadata: Metadata = { title: "CV" };

export default function PrintProfileCvPage() {
  return <ProfileCvPage />;
}
