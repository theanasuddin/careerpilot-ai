"use client";

import { LoaderCircle, Pencil, Trash2 } from "lucide-react";
import { useId, useState, type FormEvent, type KeyboardEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useAddNote, useDeleteNote, useEditNote } from "@/lib/api/applications";
import type { ApplicationDetail, ApplicationEvent } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { eventTitle, momentLabel } from "@/lib/applications";
import { cn } from "@/lib/cn";

const LONGEST = 4000;

/** Ctrl+Enter sends, as in most places where Enter starts a new line. */
function sendsWith(send: () => void) {
  return (event: KeyboardEvent) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      send();
    }
  };
}

function NewNote({ id }: { id: string }) {
  const [text, setText] = useState("");
  const add = useAddNote(id);

  function send() {
    if (text.trim() && !add.isPending) add.mutate(text.trim(), { onSuccess: () => setText("") });
  }

  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        send();
      }}
      className="space-y-3"
    >
      <Textarea
        aria-label="New note"
        placeholder="Who you talked to, what they said, what to ask next"
        rows={2}
        maxLength={LONGEST}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={sendsWith(send)}
        // The usual height would push the history off the screen.
        className="min-h-16!"
      />
      <Button type="submit" size="sm" variant="secondary" disabled={!text.trim() || add.isPending}>
        {add.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
        Add note
      </Button>
      <Problem error={add.error} />
    </form>
  );
}

function Note({ applicationId, note }: { applicationId: string; note: ApplicationEvent }) {
  const [draft, setDraft] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const edit = useEditNote(applicationId, note.id);
  const remove = useDeleteNote(applicationId, note.id);

  function save() {
    if (draft?.trim() && !edit.isPending) edit.mutate(draft.trim(), { onSuccess: () => setDraft(null) });
  }

  if (draft !== null) {
    return (
      <div className="space-y-3">
        <Textarea
          aria-label="Note"
          autoFocus
          rows={3}
          maxLength={LONGEST}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={sendsWith(save)}
          className="min-h-20!"
        />
        <div className="flex gap-2">
          <Button size="sm" variant="secondary" disabled={!draft.trim() || edit.isPending} onClick={save}>
            Save
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>
            Cancel
          </Button>
        </div>
        <Problem error={edit.error} />
      </div>
    );
  }
  return (
    <div className="flex items-start justify-between gap-3">
      <p className="min-w-0 whitespace-pre-line text-sm leading-relaxed text-fg [overflow-wrap:anywhere]">{note.text}</p>
      <div className="-mt-1 flex shrink-0">
        <Button variant="ghost" size="icon" aria-label="Change this note" title="Change" onClick={() => setDraft(note.text ?? "")}>
          <Pencil className="size-3.5!" aria-hidden="true" />
        </Button>
        <Button variant="ghost" size="icon" aria-label="Delete this note" title="Delete" onClick={() => setDeleting(true)}>
          <Trash2 className="size-3.5!" aria-hidden="true" />
        </Button>
      </div>
      <ConfirmDialog
        open={deleting}
        onOpenChange={(open) => {
          setDeleting(open);
          if (!open) remove.reset();
        }}
        title="Delete this note?"
        description="There's no way to get it back."
        confirm="Delete"
        pending={remove.isPending}
        error={messageOf(remove.error)}
        onConfirm={() => remove.mutate(undefined, { onSuccess: () => setDeleting(false) })}
      />
    </div>
  );
}

/** Notes, and everything that happened, on one line of time with the latest on top. */
export function HistoryCard({ application }: { application: ApplicationDetail }) {
  const titleId = useId();
  const { events } = application;
  const moves = events.filter(({ kind }) => kind === "stage");
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader title="Notes and history" id={titleId} />
      <NewNote id={application.id} />
      <ol className="mt-6">
        {events.map((event, index) => {
          const isNote = event.kind === "note";
          const title = eventTitle(event, moves[moves.indexOf(event) + 1]);
          // Why the agent picked it belongs to the moment when it did.
          const reason = event === moves.at(-1) && event.by_agent ? application.reason : null;
          const quoted = event.kind === "answer" ? event.text : reason;
          return (
            <li key={event.id} className="relative pb-6 pl-6 last:pb-0">
              {index === events.length - 1 ? null : (
                <span className="absolute left-[0.25rem] top-3 h-full w-px bg-line" aria-hidden="true" />
              )}
              <span
                className={cn(
                  "absolute left-0 top-1.5 size-[0.5625rem] rounded-full",
                  isNote ? "border-2 border-field bg-fill" : index === 0 || event === moves[0] ? "bg-hue" : "bg-fg-muted",
                )}
                aria-hidden="true"
              />
              <div className="space-y-1">
                <p className="flex flex-wrap items-baseline justify-between gap-x-4">
                  <span className={cn("text-sm", isNote ? "text-fg-muted" : "font-medium text-fg")}>{title}</span>
                  <time dateTime={event.at} className="font-mono text-xs text-fg-muted">
                    {momentLabel(event.at)}
                  </time>
                </p>
                {isNote ? <Note applicationId={application.id} note={event} /> : null}
                {quoted ? (
                  <p className="text-sm leading-relaxed text-fg-muted [overflow-wrap:anywhere]">&ldquo;{quoted}&rdquo;</p>
                ) : null}
              </div>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
