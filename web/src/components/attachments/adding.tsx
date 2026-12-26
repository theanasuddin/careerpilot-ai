"use client";

import { FileUp, LoaderCircle } from "lucide-react";
import { useRef, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { countOf } from "@/lib/agent";
import { ATTACHMENT_FILES } from "@/lib/attachments";

import type { Adding } from "./use-adding";

/** Opens the window with the person's files, or their camera on a phone. */
export function AddButton({
  adding: { take, progress, asking },
  size,
  variant = "secondary",
  disabled = false,
  children,
}: {
  adding: Adding;
  size?: "sm" | "md";
  variant?: "primary" | "secondary" | "ghost";
  disabled?: boolean;
  children: ReactNode;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={input}
        type="file"
        accept={ATTACHMENT_FILES}
        multiple
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(event) => {
          take([...(event.target.files ?? [])]);
          event.target.value = "";
        }}
      />
      <Button
        size={size}
        variant={variant}
        disabled={disabled || progress !== null || asking !== null}
        onClick={() => input.current?.click()}
      >
        {progress ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <FileUp aria-hidden="true" />}
        {!progress ? children : progress.of > 1 ? `Adding ${progress.at} of ${progress.of}` : "Adding it"}
      </Button>
    </>
  );
}

/** What came of it, or what we have to know first. */
export function AddingSays({ adding: { asking, answer, problems } }: { adding: Adding }) {
  return (
    <>
      {asking ? (
        <div role="group" aria-label="Your photos" className="space-y-3 rounded-lg bg-fill p-4 text-sm ring-1 ring-line">
          <p className="text-fg">Are these {asking.photos.length} photos the pages of one document?</p>
          <div className="flex flex-wrap gap-2">
            {/* Whoever chose the files with the keyboard goes on right here. */}
            <Button size="sm" autoFocus onClick={() => answer(true)}>
              Yes, one document
            </Button>
            <Button size="sm" variant="secondary" onClick={() => answer(false)}>
              No, {countOf(asking.photos.length, "document")}
            </Button>
          </div>
        </div>
      ) : null}
      <div role="alert" className="space-y-1 empty:hidden">
        {problems.map((problem) => (
          // The box around them reads them out.
          <FieldError key={problem} id={undefined}>
            {problem}
          </FieldError>
        ))}
      </div>
    </>
  );
}
