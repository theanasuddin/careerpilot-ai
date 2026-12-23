"use client";

import { useEffect } from "react";

import { LogoMark } from "@/components/brand/logo-mark";
import { PageError } from "@/components/ui/page-error";
import { applyTheme, readPreference } from "@/lib/theme";

import "./globals.css";

/** When not even the frame around all pages works. It replaces that, so it brings its own. */
export default function GlobalError({ error }: { error: unknown }) {
  useEffect(() => applyTheme(readPreference()), []);

  return (
    <html lang="en">
      <body className="flex min-h-dvh flex-col items-center justify-center gap-6 bg-fill px-5 text-center text-fg">
        <title>CareerPilot</title>
        <LogoMark className="size-10" />
        <PageError error={error} />
      </body>
    </html>
  );
}
