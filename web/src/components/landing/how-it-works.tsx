import type { ReactNode } from "react";

import { AgentPicture, BoardPicture, InterviewPicture, LetterPicture, ProfilePicture, ScorePicture } from "./pictures";

const STEPS: { title: string; body: string; picture: ReactNode }[] = [
  {
    title: "Upload your CV",
    body: "It reads your jobs, skills and languages, and you correct what it got wrong. Then you say which roles, places and ways of working you want.",
    picture: <ProfilePicture />,
  },
  {
    title: "Send an agent to look",
    body: "Tell it what you're after in your own words and watch every step it takes. It asks you before it saves or changes anything.",
    picture: <AgentPicture />,
  },
  {
    title: "See why a job fits",
    body: "Every opening gets a score out of 100, worked out by fixed rules. You see which requirements you meet, which you don't, and whether you'd need Finnish.",
    picture: <ScorePicture />,
  },
  {
    title: "Write the application",
    body: "It drafts the letter in a tone you pick or in your own, answers the questions in the form and fits your CV to the job. A sentence that goes further than your CV is underlined, and you have to settle it before you send anything. The PDFs are set in LaTeX, in a design you choose.",
    picture: <LetterPicture />,
  },
  {
    title: "Keep track of them all",
    body: "Your applications sit on one board, from saved to offer. Every morning you get an email with the few new jobs worth your time, and the app tells you when an employer has been quiet for too long.",
    picture: <BoardPicture />,
  },
  {
    title: "Get ready for the interview",
    body: "Paste the invitation, and your board knows the day, the place and the people. You see what they're likely to ask about this job, and what on your CV answers it. Practise out loud or in writing, and get a few remarks and the question that would come next.",
    picture: <InterviewPicture />,
  },
];

export function HowItWorks() {
  return (
    <section id="how-it-works" aria-labelledby="how-it-works-title" className="scroll-mt-8 py-16 md:py-24">
      <h2 id="how-it-works-title" className="text-3xl font-bold tracking-tight">
        How it works
      </h2>
      <ol className="mt-10 md:mt-14">
        {STEPS.map(({ title, body, picture }, index) => (
          <li
            key={title}
            className="relative grid items-center gap-6 pb-14 pl-8 last:pb-0 md:grid-cols-[1fr_1.1fr] md:gap-12 md:pb-20 md:pl-12"
          >
            {index < STEPS.length - 1 ? (
              <span className="absolute left-[0.3125rem] top-3 h-full w-px bg-line" aria-hidden="true" />
            ) : null}
            <span className="absolute left-0 top-1.5 size-3 rounded-full bg-hue ring-4 ring-fill" aria-hidden="true" />
            <div className="max-w-md space-y-2 md:self-start">
              <h3 className="text-xl font-semibold leading-snug tracking-tight">{title}</h3>
              <p className="leading-relaxed text-fg-muted">{body}</p>
            </div>
            {picture}
          </li>
        ))}
      </ol>
    </section>
  );
}
