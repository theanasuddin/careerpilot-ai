"use client";

import { useState } from "react";

import { useOnLeave } from "@/components/ui/use-on-leave";
import { useAddAttachment } from "@/lib/api/attachments";
import type { AttachmentDetail } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { MOST_PHOTOS, sortedOut, type Chosen } from "@/lib/attachments";

/** What the button and the lines below it need to know. */
export type Adding = {
  take: (files: File[]) => void;
  /** Which of how many is on its way. */
  progress: { at: number; of: number } | null;
  /** Several photos: one document with so many pages, or so many documents? */
  asking: Chosen | null;
  answer: (areOne: boolean) => void;
  problems: string[];
};

const each = (files: File[]) => files.map((file) => [file]);

/**
 * Takes files one document at a time, and asks when it can't know what several photos are. Where a
 * page has several buttons, `what` says which of them it was.
 */
export function useAdding<What = undefined>(onAdded: (added: AttachmentDetail[], what?: What) => void) {
  const add = useAddAttachment();
  const [what, setWhat] = useState<What>();
  const [progress, setProgress] = useState<Adding["progress"]>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [asking, setAsking] = useState<Chosen | null>(null);
  useOnLeave(() => {
    setProblems([]);
    setAsking(null);
  });

  async function run(documents: File[][], forWhat?: What) {
    const added: AttachmentDetail[] = [];
    const failed: string[] = [];
    for (const [index, files] of documents.entries()) {
      setProgress({ at: index + 1, of: documents.length });
      try {
        added.push(await add.mutateAsync(files));
      } catch (error) {
        const why = messageOf(error)!;
        failed.push(documents.length > 1 ? `${files[0].name}: ${why}` : why);
      }
    }
    setProgress(null);
    setProblems(failed);
    if (added.length) onAdded(added, forWhat);
  }

  function take(files: File[], forWhat?: What) {
    if (!files.length || progress) return;
    setProblems([]);
    setWhat(() => forWhat);
    const chosen = sortedOut(files);
    if (typeof chosen === "string") setProblems([chosen]);
    else if (chosen.photos.length > 1) setAsking(chosen);
    else void run(each(files), forWhat);
  }

  function answer(areOne: boolean) {
    if (!asking) return;
    const { pdfs, photos } = asking;
    setAsking(null);
    if (areOne && photos.length > MOST_PHOTOS) {
      setProblems([`Up to ${MOST_PHOTOS} photos make one document. Scan a longer one, and add it as a PDF.`]);
    } else {
      void run([...each(pdfs), ...(areOne ? [photos] : each(photos))], what);
    }
  }

  return { take, what, answer, asking, progress, problems };
}
