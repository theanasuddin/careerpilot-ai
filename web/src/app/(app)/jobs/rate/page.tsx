import type { Metadata } from "next";

import { RateView } from "@/components/rating/rate-view";

export const metadata: Metadata = { title: "Rate jobs" };

export default function RatePage() {
  return <RateView />;
}
