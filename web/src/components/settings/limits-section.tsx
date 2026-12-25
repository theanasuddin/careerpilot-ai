"use client";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { timeLabel } from "@/lib/agent";
import type { ModelUse, Share } from "@/lib/api/client";
import { useModels, useShares } from "@/lib/api/shares";
import { cn } from "@/lib/cn";

/** What each of them is called, in the order they're shown. */
const NAMES: Record<Share["what"], string> = {
  run_agent: "Goals for the agent",
  write_letter: "Cover letters",
  write_answer: "Answers for application forms",
  write_sentence: "Sentences rewritten",
  suggest_cv: "CVs adapted to a job",
  prepare_interview: "Interviews prepared",
  practise_answer: "Practised answers looked at",
  hear_answer: "Spoken answers written down",
  explain_match: "Matches explained",
  read_cv: "CVs read by a model",
  add_job: "Jobs added by you",
  open_link: "Links opened for you",
  read_picture: "Pictures of ads read",
  add_employer: "Employers added by you",
  try_email: "Test emails",
};
const ORDER = Object.keys(NAMES) as Share["what"][];

export function LimitsSection({ inDemo }: { inDemo: boolean }) {
  return (
    <Card id="limits" aria-labelledby="limits-title" className="scroll-mt-24">
      <CardHeader
        id="limits-title"
        title="Daily limits"
        description={
          inDemo
            ? "With an account you get this much per day. In the demo only the agent's goals count."
            : "The language models are free, and everyone here shares them. So there's only this much per day."
        }
      />
      <Shares />
      {inDemo ? null : <Models />}
    </Card>
  );
}

function Shares() {
  const { data, error, refetch } = useShares();
  if (!data) {
    if (!error) return <Skeleton className="h-52 rounded-lg" />;
    return (
      <div className="space-y-3">
        <Problem error={error} />
        <Button variant="secondary" size="sm" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  const shares = data.shares.toSorted((one, other) => ORDER.indexOf(one.what) - ORDER.indexOf(other.what));
  return (
    <>
      <ul className="grid gap-x-10 gap-y-4 sm:grid-cols-2">
        {shares.map(({ what, left, a_day }) => (
          <li key={what} className="space-y-2">
            <p className="flex items-baseline justify-between gap-4 text-sm">
              <span className="text-fg">{NAMES[what]}</span>{" "}
              <span className="shrink-0 text-xs tabular-nums text-fg-muted">
                {left ? `${left} of ${a_day} left` : `All ${a_day} used`}
              </span>
            </p>
            <div className="h-1 overflow-hidden rounded-full bg-line" aria-hidden="true">
              <div
                className={cn("h-full rounded-full bg-fg/70", !left && "hidden")}
                style={{ width: `${(left / a_day) * 100}%` }}
              />
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-6 text-xs leading-relaxed text-fg-muted">
        All of it is back at {timeLabel(new Date(data.renews_at))}.
      </p>
    </>
  );
}

const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });

/** How much of the free plans is used. Without it the card is still complete, so when it doesn't
 * load, nothing is said. */
function Models() {
  const { data } = useModels();
  if (!data) return null;
  return (
    <div className="mt-6 border-t border-line pt-5">
      <h3 className="text-sm font-medium text-fg">The models, in the last 24 hours</h3>
      <table className="mt-3 w-full text-left text-xs text-fg-muted">
        <thead>
          <tr className="align-baseline [&>th]:pb-2 [&>th]:font-normal">
            <th scope="col">Model</th>
            <th scope="col">Questions</th>
            <th scope="col">Tokens</th>
            <th scope="col" className="text-right">
              Usual time
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line border-t border-line">
          {data.models.map((model) => (
            <ModelRow key={`${model.provider} ${model.name}`} model={model} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ModelRow({ model }: { model: ModelUse }) {
  const { name, provider, questions, questions_a_day, tokens, tokens_a_day, seconds, back_at } = model;
  return (
    <tr className="align-baseline [&>td]:py-2.5 [&>td]:pr-4 [&>td]:tabular-nums">
      <th scope="row" className="py-2.5 pr-4 font-normal">
        <span className="font-mono text-fg">{name}</span>
        <span className="block">
          {provider}
          {back_at ? `, full until ${timeLabel(new Date(back_at))}` : ""}
        </span>
      </th>
      <td>{questions_a_day ? `${questions} of ${questions_a_day}` : questions}</td>
      <td>{tokens_a_day ? `${compact.format(tokens)} of ${compact.format(tokens_a_day)}` : compact.format(tokens)}</td>
      <td className="pr-0! text-right">{seconds === null ? "" : `${seconds} s`}</td>
    </tr>
  );
}
