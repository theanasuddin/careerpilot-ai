"use client";

import type { ReactNode } from "react";

import { Glow } from "@/components/ui/glow";

import { CommandPalette } from "./command-palette";
import { MobileHeader } from "./mobile-header";
import { PaletteProvider } from "./palette-context";
import { QueryProvider } from "./query-provider";
import { Sidebar } from "./sidebar";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <QueryProvider>
      <PaletteProvider>
        <a
          href="#main"
          className="sr-only z-50 rounded-md bg-accent-fill px-3 py-2 text-sm text-white focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
        >
          Skip to content
        </a>
        <Sidebar />
        <MobileHeader />
        <div className="relative isolate lg:pl-64">
          <Glow />
          {/* A page that needs room for two columns marks one of its elements with data-wide. */}
          <main id="main" className="mx-auto w-full max-w-4xl px-5 py-8 has-data-wide:max-w-7xl md:px-10 md:py-12">
            {children}
          </main>
        </div>
        <CommandPalette />
      </PaletteProvider>
    </QueryProvider>
  );
}
