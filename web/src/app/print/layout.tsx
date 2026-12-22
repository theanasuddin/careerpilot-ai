import type { ReactNode } from "react";

import { QueryProvider } from "@/components/shell/query-provider";

/** Pages for paper: signed in like the rest of the app, without its menus. */
export default function PrintLayout({ children }: { children: ReactNode }) {
  return <QueryProvider>{children}</QueryProvider>;
}
