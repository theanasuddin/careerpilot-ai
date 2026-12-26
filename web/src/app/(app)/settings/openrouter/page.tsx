import type { Metadata } from "next";

import { ArrivalView } from "@/components/models/arrival-view";

export const metadata: Metadata = { title: "Connecting your account" };

export default function OpenRouterPage() {
  return <ArrivalView />;
}
