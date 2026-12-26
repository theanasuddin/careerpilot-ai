import type { Metadata } from "next";

import { WritingView } from "@/components/writing/writing-view";

export const metadata: Metadata = { title: "How you write" };

export default function WritingPage() {
  return <WritingView />;
}
