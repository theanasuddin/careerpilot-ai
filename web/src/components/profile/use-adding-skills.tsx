"use client";

import type { ReactNode } from "react";

import { Problem } from "@/components/ui/problem";
import { UndoNote } from "@/components/ui/undo-note";
import { useUndoable } from "@/components/ui/use-undoable";
import { useAddSkills, useUndoOnProfile, type ProfileChange } from "@/lib/api/undo";
import { joined } from "@/lib/attachments";

export type AddingSkills = {
  /** Puts these on their profile. */
  add: (names: string[]) => void;
  busy: boolean;
  /** What went wrong, and the note that it's done, which can take it back. */
  says: ReactNode;
};

/** Skills that go on the profile with one press, wherever an ad or a document names them. */
export function useAddingSkills(): AddingSkills {
  const adding = useAddSkills();
  const undo = useUndoOnProfile();
  const [last, setLast] = useUndoable<{ names: string[]; change: ProfileChange }>();

  return {
    busy: adding.isPending || undo.isPending,
    add(names) {
      setLast(null);
      undo.reset();
      adding.mutate(names, { onSuccess: (change) => setLast({ names, change }) });
    },
    says: (
      <>
        <Problem error={adding.error ?? undo.error} />
        {last ? (
          <UndoNote
            onUndo={() => {
              undo.mutate(last.change);
              setLast(null);
            }}
            onClose={() => setLast(null)}
          >
            <span className="text-fg">
              {joined(last.names)} {last.names.length === 1 ? "is" : "are"} on your profile now.
            </span>
          </UndoNote>
        ) : null}
      </>
    ),
  };
}
