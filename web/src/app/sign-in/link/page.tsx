import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { EnterForm } from "./enter-form";

export const metadata: Metadata = { title: "Sign in" };

/**
 * Behind the links in our emails. Each of them works once, and some mail programs open every
 * link to check it. So nothing happens here until someone presses the button.
 */
export default function LinkPage({ searchParams }: PageProps<"/sign-in/link">) {
  return (
    <Suspense fallback={<div className="h-52" />}>
      <Door searchParams={searchParams} />
    </Suspense>
  );
}

async function Door({ searchParams }: Pick<PageProps<"/sign-in/link">, "searchParams">) {
  const { token_hash: tokenHash, type, next } = await searchParams;
  if (typeof tokenHash !== "string" || typeof type !== "string") redirect("/sign-in");
  const invited = type === "invite";

  return (
    <>
      <h1 className="text-2xl font-bold tracking-tight">
        {invited ? "You're invited to CareerPilot" : "Sign in"}
      </h1>
      <p className="mt-2 text-sm leading-relaxed text-fg-muted">
        {invited
          ? "It finds jobs that fit your CV, says why they do, and helps you write the application."
          : "One press, and you're in."}
      </p>
      <EnterForm tokenHash={tokenHash} type={type} next={typeof next === "string" ? next : ""}>
        {invited ? "Accept the invite" : "Sign in"}
      </EnterForm>
      <p className="mt-4 text-xs leading-relaxed text-fg-muted">
        {invited
          ? "There's no password. Next time, type your email address on the sign-in page and you get a link."
          : "Why the button? Some mail programs open every link to check it, and this one works only once."}
      </p>
    </>
  );
}
