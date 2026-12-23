import type { Metadata, Viewport } from "next";

import { DEMO_SCRIPT } from "@/lib/demo";
import { THEME_SCRIPT } from "@/lib/theme";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "CareerPilot", template: "%s | CareerPilot" },
  description:
    "A job search agent for software, data and AI roles in Finland and Europe. It finds openings, explains how well each one fits and helps you apply.",
  // Invite-only while in testing. Search engines can index it after launch.
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  colorScheme: "dark light",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f5f5f5" },
    { media: "(prefers-color-scheme: dark)", color: "#0f0f0f" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Before first render, so dark mode never flashes light and the demo's bar doesn't jump in. */}
        <script dangerouslySetInnerHTML={{ __html: `${THEME_SCRIPT};${DEMO_SCRIPT}` }} />
      </head>
      <body className="min-h-dvh bg-fill text-fg">{children}</body>
    </html>
  );
}
