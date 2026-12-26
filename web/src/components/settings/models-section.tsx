"use client";

import { LoaderCircle, Unplug } from "lucide-react";
import { useState, type ReactNode } from "react";

import { ConnectButton } from "@/components/models/connect-button";
import { ModelPicker } from "@/components/models/model-picker";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import type { ModelAccount, ModelChoices, WorkKind } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useCredit, useDisconnectAccount, useModelChoices, usePickModel } from "@/lib/api/models";
import { momentPhrase } from "@/lib/applications";
import { aboutPick, dollars, KINDS, nameOf, onlyPick, WORK } from "@/lib/models";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

export function ModelsSection({ inDemo }: { inDemo: boolean }) {
  return (
    <Card id="models" aria-labelledby="models-title" className="scroll-mt-24">
      <CardHeader
        id="models-title"
        title="Models"
        alone={inDemo}
        description={
          inDemo
            ? "The demo asks no models. With an account you can pick one for each kind of work: a free one, or a stronger one through an account of your own."
            : "Landswell uses free models and picks the one that suits the work. You can pick one yourself."
        }
      />
      {inDemo ? null : <Choices />}
    </Card>
  );
}

function Choices() {
  const { data: choices, error, refetch } = useModelChoices();
  const [open, setOpen] = useState<WorkKind | null>(null);
  // It closes with an animation, and its title shouldn't change on the way.
  const [last, setLast] = useState<WorkKind>("writing");
  const pick = usePickModel();
  if (!choices) {
    if (!error) return <Skeleton className="h-64 rounded-lg" />;
    return (
      <div className="space-y-3">
        <Problem error={error} />
        <Button variant="secondary" size="sm" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  const only = onlyPick(choices);
  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <ul className="divide-y divide-line border-y border-line">
          {choices.work.map((work) => (
            <li key={work.kind} className="flex items-start justify-between gap-4 py-3.5">
              <div className="min-w-0 space-y-0.5 sm:grid sm:flex-1 sm:grid-cols-[13rem_1fr] sm:gap-x-4 sm:space-y-0">
                <p className="text-sm text-fg-muted">{WORK[work.kind].label}</p>
                <div className="min-w-0 space-y-0.5">
                  <p className="text-sm font-medium text-fg [overflow-wrap:anywhere]">{nameOf(work)}</p>
                  <p className="text-xs leading-relaxed text-fg-muted">{aboutPick(work)}</p>
                </div>
              </div>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  setLast(work.kind);
                  setOpen(work.kind);
                }}
              >
                Change <span className="sr-only">the model for: {WORK[work.kind].label}</span>
              </Button>
            </li>
          ))}
        </ul>
        {only ? (
          <Button
            size="sm"
            variant="ghost"
            className="-ml-2 max-w-full"
            disabled={pick.isPending}
            onClick={() => pick.mutate({ kinds: KINDS, name: only.name, own: only.own })}
          >
            {pick.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            <span className="truncate">Use {only.title} for everything</span>
          </Button>
        ) : null}
        <Problem error={pick.error} />
      </div>
      <ModelPicker
        kind={open ?? last}
        choices={choices}
        open={open !== null}
        onOpenChange={(next) => {
          if (!next) setOpen(null);
        }}
      />
      {choices.account ? (
        <Connected account={choices.account} choices={choices} />
      ) : choices.connect_at ? (
        <NotConnected connectAt={choices.connect_at} />
      ) : null}
    </div>
  );
}

function AccountPart({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-labelledby="openrouter-title" className="space-y-3 rounded-lg p-4 ring-1 ring-line">
      <h3 id="openrouter-title" className="text-sm font-medium text-fg">
        {title}
      </h3>
      {children}
    </section>
  );
}

function NotConnected({ connectAt }: { connectAt: string }) {
  return (
    <AccountPart title="Stronger models, through an account of your own">
      <p className="text-sm leading-relaxed text-fg-muted">
        OpenRouter has one account for the models of some sixty companies, among them the strongest there are. You pay
        there for what you use, usually a few cents a letter, and one of the good ones is free. We only list models that
        keep nothing of what they read.
      </p>
      <ConnectButton connectAt={connectAt} variant="secondary" />
    </AccountPart>
  );
}

/** What to do about it, when there's something that they can do. */
function Remedy({ account, connectAt }: { account: ModelAccount; connectAt: string | null }) {
  const { trouble, page } = account;
  if (trouble === "disconnected") {
    return connectAt ? <ConnectButton connectAt={connectAt}>Connect it again</ConnectButton> : null;
  }
  const place = {
    no_credit: { href: new URL("/settings/credits", page).toString(), label: "Add credit at OpenRouter" },
    limit: { href: page, label: "Change the limit at OpenRouter" },
  }[trouble as string];
  if (!place) return null;
  return (
    <p className="text-sm">
      <a href={place.href} target="_blank" rel="noopener noreferrer" className={linkClasses}>
        {place.label} <span className="sr-only">(opens in a new tab)</span>
      </a>
    </p>
  );
}

function Connected({ account, choices }: { account: ModelAccount; choices: ModelChoices }) {
  const lost = account.trouble === "disconnected";
  const { data: credit } = useCredit(!lost);
  const disconnect = useDisconnectAccount();
  const [asking, setAsking] = useState(false);
  const unused = !choices.work.some(({ picked }) => picked?.own);
  const facts = credit
    ? [
        `${dollars(credit.used_this_month)} used this month`,
        credit.left === null ? null : `${dollars(credit.left)} left of the limit you've set for Landswell`,
        credit.free_left === null
          ? null
          : `${credit.free_left} of ${credit.free_a_day} questions to free models left today`,
      ].filter(Boolean)
    : [];

  return (
    <AccountPart title="Your OpenRouter account">
      <p className="text-sm leading-relaxed text-fg-muted">
        Connected {momentPhrase(account.connected_at)}.{facts.length ? ` ${facts.join(", ")}.` : ""} When a model
        there can&apos;t answer, a free one takes over.
      </p>
      {account.said ? (
        <div role="status" className="space-y-2">
          <CheckNote className="text-sm!">{account.said}</CheckNote>
          <Remedy account={account} connectAt={choices.connect_at} />
        </div>
      ) : unused ? (
        <p className="text-sm leading-relaxed text-fg">
          Nothing goes through it yet. Press Change beside the work that you want a stronger model for.
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <a href={account.page} target="_blank" rel="noopener noreferrer" className={`text-sm ${linkClasses}`}>
          Landswell&apos;s key at OpenRouter <span className="sr-only">(opens in a new tab)</span>
        </a>
        <Button size="sm" variant="ghost" onClick={() => setAsking(true)}>
          <Unplug aria-hidden="true" />
          Disconnect
        </Button>
      </div>
      <ConfirmDialog
        open={asking}
        onOpenChange={(next) => {
          setAsking(next);
          if (!next) disconnect.reset();
        }}
        title="Disconnect your OpenRouter account?"
        description="Landswell forgets the key, and free models do the work again. The key itself stays in your account until you delete it on its page there."
        confirm="Disconnect"
        pending={disconnect.isPending}
        error={messageOf(disconnect.error)}
        onConfirm={() => disconnect.mutate(undefined, { onSuccess: () => setAsking(false) })}
      />
    </AccountPart>
  );
}
