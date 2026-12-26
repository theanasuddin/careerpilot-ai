"use client";

import { LoaderCircle, Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { Field, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useFocusSoon } from "@/components/ui/use-focus-soon";
import { useSaveStories } from "@/lib/api/stories";
import { cn } from "@/lib/cn";
import { MAX_STORIES, MAX_STORY, TOPICS, topicsFor, type Story, type StoryTopic } from "@/lib/stories";

/** So many to pick from at once. The others are behind a button. */
const FEW = 5;
/** From here on it says how much room is left. */
const GETS_LONG = MAX_STORY * 0.8;

function StoryForm({
  topic,
  told,
  saving,
  error,
  onSave,
  onCancel,
}: {
  topic: StoryTopic;
  /** What there is already. */
  told: string;
  saving: boolean;
  error: unknown;
  onSave: (text: string) => void;
  onCancel: () => void;
}) {
  const id = useId();
  const [text, setText] = useState(told);
  const field = useRef<HTMLTextAreaElement>(null);
  const { label, hint, example, inLetters } = TOPICS[topic];
  useUnsavedWarning(text.trim() !== told);
  useEffect(() => field.current?.focus(), []);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim() && !saving) onSave(text.trim());
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <Field
        id={id}
        label={label}
        hint={
          <>
            {hint}
            {text.length > GETS_LONG ? (
              <span className="tabular-nums">
                {" "}
                {text.length.toLocaleString("en")} of {MAX_STORY.toLocaleString("en")} characters.
              </span>
            ) : null}
          </>
        }
      >
        <Textarea
          ref={field}
          id={id}
          aria-describedby={`${id}-hint`}
          value={text}
          maxLength={MAX_STORY}
          placeholder={example}
          onChange={(event) => setText(event.target.value)}
          className="min-h-24! field-sizing-content"
        />
      </Field>
      <p className="max-w-prose text-xs leading-relaxed text-fg-muted">
        {inLetters
          ? "A letter may use it when it has to do with the job."
          : "It only comes up when an employer asks for it."}{" "}
        The model that writes for you reads it, except for sentences about pay, permits and your first day.
      </p>
      <Problem error={error} />
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={saving || !text.trim()}>
          {saving ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save
        </Button>
        <Button variant="ghost" size="sm" disabled={saving} onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

/** What someone would tell in an interview and wouldn't put on a CV. */
export function StoriesCard({ stories }: { stories: Story[] }) {
  const save = useSaveStories();
  // Which one is being written: one that's there, or a new one about this.
  const [open, setOpen] = useState<number | StoryTopic | null>(null);
  const [all, setAll] = useState(false);
  const [removed, setRemoved] = useState<{ story: Story; index: number } | null>(null);
  const card = useRef<HTMLElement>(null);
  const focusSoon = useFocusSoon(card);
  const titleId = useId();
  const topics = topicsFor(stories);

  function show(next: number | StoryTopic) {
    save.reset();
    setRemoved(null);
    setOpen(next);
  }

  /** What had the keyboard is gone, so it goes on from here. */
  const goOn = (at: number | StoryTopic | null) => focusSoon(`[data-focus="${at}"]`);

  function close(at = open) {
    save.reset();
    setOpen(null);
    goOn(at);
  }

  const store = (next: Story[]) => save.mutateAsync(next).then(() => true, () => false);

  async function submit(text: string) {
    const next =
      typeof open === "number"
        ? stories.map((story, index) => (index === open ? { ...story, text } : story))
        : [...stories, { topic: open as StoryTopic, text }];
    // A new one is the last of them.
    if (await store(next)) close(typeof open === "number" ? open : stories.length);
  }

  async function remove(index: number) {
    const story = stories[index];
    setRemoved(null);
    if (await store(stories.toSpliced(index, 1))) setRemoved({ story, index });
  }

  async function putBack() {
    if (removed && (await store(stories.toSpliced(removed.index, 0, removed.story)))) setRemoved(null);
  }

  const form = (topic: StoryTopic, told: string) => (
    <StoryForm
      topic={topic}
      told={told}
      saving={save.isPending}
      error={save.error}
      onSave={(text) => void submit(text)}
      onCancel={() => close()}
    />
  );

  return (
    <Card ref={card} id="stories" aria-labelledby={titleId} className="scroll-mt-24">
      <CardHeader
        id={titleId}
        title="More about you"
        description="What you'd tell in an interview and wouldn't put on a CV. Letters, answers and interview practice draw on it. It never goes on your CV."
      />
      {stories.length ? (
        <ul aria-label="What you've told" className="divide-y divide-line border-b border-line">
          {stories.map((story, index) => {
            const { label, inLetters } = TOPICS[story.topic];
            return (
              <li key={index} className="py-5 first:pt-0">
                {open === index ? (
                  form(story.topic, story.text)
                ) : (
                  <>
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
                        <h3 className="font-semibold leading-snug text-fg">{label}</h3>
                        {inLetters ? null : <Chip>Only when asked</Chip>}
                      </div>
                      {open === null ? (
                        <div className="-mr-1 -mt-1 flex shrink-0">
                          <Button
                            variant="ghost"
                            size="icon"
                            disabled={save.isPending}
                            onClick={() => show(index)}
                            data-focus={index}
                          >
                            <Pencil aria-hidden="true" />
                            <span className="sr-only">Edit: {label}</span>
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon"
                            disabled={save.isPending}
                            onClick={() => void remove(index)}
                          >
                            <Trash2 aria-hidden="true" />
                            <span className="sr-only">Remove: {label}</span>
                          </Button>
                        </div>
                      ) : null}
                    </div>
                    <p className="mt-1.5 max-w-prose whitespace-pre-line text-sm leading-relaxed text-fg-muted [overflow-wrap:anywhere]">
                      {story.text}
                    </p>
                  </>
                )}
              </li>
            );
          })}
        </ul>
      ) : null}
      <div className={cn(stories.length > 0 && "mt-5")}>
        {typeof open === "string" ? (
          form(open, "")
        ) : open === null && stories.length < MAX_STORIES ? (
          <div role="group" aria-label="Tell about" className="flex flex-wrap items-center gap-2">
            {topics.slice(0, all ? undefined : FEW).map((topic) => (
              <Button
                key={topic}
                variant="secondary"
                size="sm"
                disabled={save.isPending}
                onClick={() => show(topic)}
                data-focus={topic}
              >
                <Plus aria-hidden="true" />
                {TOPICS[topic].label}
              </Button>
            ))}
            {all ? null : (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setAll(true);
                  goOn(topics[FEW]);
                }}
              >
                More ideas
              </Button>
            )}
          </div>
        ) : null}
      </div>
      <div role="status" aria-live="polite">
        {removed && open === null ? (
          <p className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-fg-muted">
            <span>Removed &ldquo;{TOPICS[removed.story.topic].label}&rdquo;.</span>
            <button
              type="button"
              onClick={() => void putBack()}
              disabled={save.isPending}
              className="font-medium text-accent-text underline-offset-4 hover:underline"
            >
              Undo
            </button>
          </p>
        ) : null}
      </div>
      {open === null ? <Problem error={save.error} /> : null}
    </Card>
  );
}
