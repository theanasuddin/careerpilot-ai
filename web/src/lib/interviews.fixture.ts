import type { ApplicationDetail, Interview, InterviewQuestion, Preparation, Try } from "@/lib/api/client";

/** Made-up interviews and questions for the tests. */

export function anInterview(more: Partial<Interview> = {}): Interview {
  return {
    id: "i1",
    name: "Technical interview",
    on: "2026-12-29",
    at: "13:00",
    kind: "video",
    minutes: 60,
    place: "https://teams.microsoft.com/l/meetup-join/abc",
    people: ["Petra Salo, Team Lead"],
    notes: null,
    over: false,
    ...more,
  };
}

export function aQuestion(id: string, more: Partial<InterviewQuestion> = {}): InterviewQuestion {
  return {
    id,
    topic: "work",
    question: `Question ${id}`,
    then_ask: null,
    why: { text: "Run the nightly jobs for payments", where: "The work" },
    outline: [],
    notes: "",
    ready: false,
    chosen: false,
    asked: false,
    can_practise: true,
    story: null,
    tries: [],
    ...more,
  };
}

export function aTry(id: string, more: Partial<Try> = {}): Try {
  return {
    id,
    asked: "Question q1",
    answer: "I moved the nightly jobs to Airflow.",
    seconds: null,
    remarks: [
      { kind: "works", text: "It shows what you did yourself.", quote: "I moved the nightly jobs" },
      { kind: "change", text: "Say what changed for the people who use it.", quote: null },
    ],
    next_question: "How did you know that it worked?",
    made_by: "qwen3.8-27b on Groq",
    created_at: "2026-12-22T08:00:00Z",
    ...more,
  };
}

export function aPreparation(more: Partial<Preparation> = {}): Preparation {
  return {
    status: "ready",
    problem: null,
    retry_at: null,
    made_by: "qwen3.8-27b on Groq",
    focus: "technical",
    questions: [aQuestion("q1"), aQuestion("q2", { topic: "motive" }), aQuestion("q3", { topic: "story" })],
    for_them: [aQuestion("t1", { topic: "for_them", question: "Who would I work with?", can_practise: false })],
    points: [{ text: "Moved 40 pipelines to Airflow", where: "Data Engineer, Kuura Retail" }],
    own_points: false,
    gap: null,
    good_to_know: [],
    take_along: null,
    can_hear: false,
    practice_left: 40,
    practice_a_day: 40,
    ...more,
  };
}

export function anApplication(more: Partial<ApplicationDetail> = {}): ApplicationDetail {
  return {
    id: "a1",
    stage: "interview",
    next: null,
    interview: null,
    interviews: [],
    job: { title: "Data Engineer", company: { name: "Kaarnavene Labs" } },
    ...more,
  } as unknown as ApplicationDetail;
}
