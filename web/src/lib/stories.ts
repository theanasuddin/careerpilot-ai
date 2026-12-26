import type { FullProfile } from "@/lib/api/client";

export type Story = FullProfile["stories"][number];
export type StoryTopic = Story["topic"];

// The same as on the server.
export const MAX_STORIES = 20;
export const MAX_STORY = 1_500;

type Topic = {
  label: string;
  /** What to tell about it. */
  hint: string;
  /** How somebody else told it. */
  example: string;
  /** Whether a letter may bring it up. The others wait until an employer asks. */
  inLetters?: boolean;
};

export const TOPICS: Record<StoryTopic, Topic> = {
  proud: {
    label: "What you're proud of",
    hint: "What it was, and what you did yourself. It doesn't have to be from work.",
    example:
      "Nobody could say which machines stood idle, so I built a page for it. A year later it hung on the wall of every hall.",
    inLetters: true,
  },
  enjoys: {
    label: "What you like about the work",
    hint: "The part of a day you'd keep if you could only keep one.",
    example: "When a test fails for a reason nobody expected. I can spend an afternoon on that and forget to eat.",
    inLetters: true,
  },
  path: {
    label: "How you got into this",
    hint: "The first thing you made, or what made you change course.",
    example:
      "I was a nurse for six years. Our shifts lived in a spreadsheet that broke every month, and mending it was the part of the day I looked forward to.",
    inLetters: true,
  },
  mistake: {
    label: "A mistake, and what came of it",
    hint: "What went wrong, what you did then, and what you do differently now.",
    example:
      "I deleted a table that I took for a copy. We had it back in two hours. Now I rename things first, and delete them a week later.",
  },
  conflict: {
    label: "A disagreement",
    hint: "What it was about, what you did, and how it ended.",
    example:
      "A colleague wanted to write the service again, and I wanted to mend it. We gave each way two days and compared. My colleague was right.",
  },
  next: {
    label: "What you'd like to do next",
    hint: "What you want to learn, or be doing in a few years.",
    example: "Lead a small team in two or three years, and still write code on most days.",
    inLetters: true,
  },
  asked_for: {
    label: "What people ask you for help with",
    hint: "What colleagues or friends come to you for, and the last time they did.",
    example: "When a query is slow, people turn their chairs towards me.",
    inLetters: true,
  },
  feedback: {
    label: "What others say about you",
    hint: "A sentence from a manager, a colleague or a customer, the way they said it.",
    example: "My last manager wrote that I'm the one who asks what the customer will see.",
  },
  hard: {
    label: "What you still find hard",
    hint: "And what you do about it. It's the honest answer when somebody asks about your weaknesses.",
    example: "I say yes too quickly. Now I ask for a day before I promise a date.",
  },
  leaving: {
    label: "Why you want a new job",
    hint: "What you're looking for that your job now can't give you.",
    example: "We look after one product, and I've learned what it can teach me. I'd like to build something from the start.",
  },
  free_time: {
    label: "What you do when you don't work",
    hint: "Clubs, sports, things you make, people you help.",
    example: "I run the lights at an amateur theatre. Nothing teaches you to prepare like a premiere.",
  },
  other: {
    label: "Something else",
    hint: "Anything an employer should know that isn't on your CV.",
    example: "I've started over in three countries, so I'm used to rooms where I know nobody.",
    inLetters: true,
  },
};

const ORDER = Object.keys(TOPICS) as StoryTopic[];

/** What there is to tell about, and first what they haven't told about yet. */
export function topicsFor(stories: Story[]): StoryTopic[] {
  const told = new Set(stories.map(({ topic }) => topic));
  return [...ORDER.filter((topic) => !told.has(topic)), ...ORDER.filter((topic) => told.has(topic))];
}
