"use client";

import type { ReactNode } from "react";

import { useInDemo } from "./use-in-demo";

/**
 * One thing in the demo and another with an account, for parts of a page that need no data. Their
 * HTML is the same for everybody, so until the scripts have loaded CSS picks the right one.
 */
export function DemoOr({ demo, children }: { demo: ReactNode; children: ReactNode }) {
  const inDemo = useInDemo();
  return (
    <>
      <div className="hidden demo:block">{demo}</div>
      {inDemo ? null : <div className="demo:hidden">{children}</div>}
    </>
  );
}
