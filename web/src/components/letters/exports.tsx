"use client";

import { DesignLink } from "@/components/design/design-link";
import { FileButtons } from "@/components/documents/file-buttons";
import type { WrittenText } from "@/lib/api/client";
import { useDownloadText } from "@/lib/api/texts";

/** Ways to take an approved letter to where it's needed. */
export function Exports({ applicationId, letter, name }: { applicationId: string; letter: WrittenText; name: string }) {
  return (
    <FileButtons primary download={useDownloadText(letter.id, name)} text={letter.body}>
      <DesignLink applicationId={applicationId} show="letter" />
    </FileButtons>
  );
}
