"use client";

import { ArrowLeft, Check, RotateCw } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { DemoOr } from "@/components/demo/demo-or";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { LoadError } from "@/components/ui/load-error";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { useApplication } from "@/lib/api/applications";
import type { InterviewQuestion, Preparation } from "@/lib/api/client";
import { usePreparation } from "@/lib/api/interviews";
import { aRound, practiceHref, practisedLabel } from "@/lib/interviews";

import { Practice, type Way } from "./practice";

/** What was in the round, and how far they are with each. */
function RoundDone({
  applicationId,
  questions,
  onAgain,
}: {
  applicationId: string;
  questions: InterviewQuestion[];
  onAgain: () => void;
}) {
  return (
    <Card className="space-y-5">
      <CardHeader
        title="That was the round"
        description="Come back tomorrow for the same ones. It's the second time that makes them easy."
        alone
      />
      <ul className="divide-y divide-line border-y border-line">
        {questions.map((question) => (
          <li key={question.id} className="flex items-start justify-between gap-4 py-3 text-sm">
            <Link
              href={practiceHref(applicationId, question.id)}
              className="min-w-0 text-fg [overflow-wrap:anywhere] hover:text-accent-text"
            >
              {question.question}
            </Link>
            <span className="flex shrink-0 items-center gap-1 text-xs text-fg-muted">
              {question.ready ? (
                <>
                  <Check className="size-3.5 text-success" aria-hidden="true" />
                  Ready
                </>
              ) : question.tries.length ? (
                practisedLabel(question.tries.length)
              ) : (
                "Skipped"
              )}
            </span>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <ButtonLink href={`/applications/${applicationId}/interview`}>Back to your preparation</ButtonLink>
        <Button variant="secondary" onClick={onAgain}>
          <RotateCw aria-hidden="true" />
          Another round
        </Button>
      </div>
    </Card>
  );
}

/** One question after the other, or only the one they chose. */
function Round({
  applicationId,
  preparation,
  only,
}: {
  applicationId: string;
  preparation: Preparation;
  only: string | null;
}) {
  const router = useRouter();
  const { questions } = preparation;
  const choose = () => (only ? [only] : aRound(questions).map(({ id }) => id));
  const [ids, setIds] = useState(choose);
  const [at, setAt] = useState(0);
  const [way, setWay] = useState<Way>("say");
  const [language, setLanguage] = useState("en");
  // Some of them may be gone by now.
  const round = ids.flatMap((id) => questions.find((question) => question.id === id) ?? []);
  const question = round[at];

  function begin() {
    setIds(choose());
    setAt(0);
  }
  useOnLeave(() => {
    if (!question) begin();
  });

  if (!round.length) {
    return (
      <Card className="space-y-4">
        <CardHeader
          title="Nothing to practise yet"
          description={
            preparation.status === "writing"
              ? "Your questions are being put together. It takes a few seconds."
              : "First we find the questions that this job is likely to bring."
          }
          alone
        />
        <ButtonLink href={`/applications/${applicationId}/interview`}>Go to your preparation</ButtonLink>
      </Card>
    );
  }
  if (!question) return <RoundDone applicationId={applicationId} questions={round} onAgain={begin} />;
  return (
    <Practice
      key={question.id}
      applicationId={applicationId}
      question={question}
      preparation={preparation}
      place={only ? null : `${at + 1} of ${round.length}`}
      way={way}
      onWay={setWay}
      language={language}
      onLanguage={setLanguage}
      next={only ? "Back to your preparation" : at + 1 < round.length ? "Next question" : "Finish the round"}
      onNext={() => {
        if (only) return router.push(`/applications/${applicationId}/interview`);
        setAt(at + 1);
        window.scrollTo({ top: 0 });
      }}
    />
  );
}

/** Practice for an interview, a few questions at a time. */
export function PracticeView({ applicationId }: { applicationId: string }) {
  const only = useSearchParams().get("question");
  const application = useApplication(applicationId);
  const preparation = usePreparation(applicationId);
  const queries = [application, preparation];
  const error = queries.find((query) => query.error && !query.data)?.error;

  return (
    <article className="space-y-6">
      <Link
        href={`/applications/${applicationId}/interview`}
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to your preparation
      </Link>
      <PageHeader
        title="Practice"
        description={
          <DemoOr demo="Type an answer, and simple rules look at it. With an account you can say it out loud, and a model tells you what a listener would.">
            {application.data ? (
              <>
                For your interview at {application.data.job.company.name}. No grades: you hear what works, what to
                change, and what they might ask next.
              </>
            ) : (
              "No grades: you hear what works, what to change, and what they might ask next."
            )}
          </DemoOr>
        }
      />
      {application.data && preparation.data ? (
        <>
          <title>{`Practice for ${application.data.job.company.name} | Applications | Landswell`}</title>
          <Round key={only ?? "round"} applicationId={applicationId} preparation={preparation.data} only={only} />
        </>
      ) : error ? (
        <LoadError
          error={error}
          onRetry={() => {
            for (const query of queries) if (query.error) void query.refetch();
          }}
        />
      ) : (
        <div className="space-y-6">
          <Skeleton className="h-44 rounded-xl" />
          <Skeleton className="h-36 rounded-lg" />
        </div>
      )}
    </article>
  );
}
