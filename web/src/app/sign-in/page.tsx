import type { Metadata } from "next";
import { Suspense } from "react";

import { SignInForm } from "./sign-in-form";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <>
      <h1 className="text-2xl font-bold tracking-tight">Sign in</h1>
      <p className="mt-2 text-sm leading-relaxed text-fg-muted">
        CareerPilot is invite-only while it&apos;s being tested. Use the email address your invite went
        to.
      </p>
      <Suspense fallback={<div className="mt-6 h-[8.5rem]" />}>
        <SignInForm />
      </Suspense>
    </>
  );
}
