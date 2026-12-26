"use client";

import { Files } from "lucide-react";

import { DesignLink } from "@/components/design/design-link";
import { FileButtons } from "@/components/documents/file-buttons";
import { Button } from "@/components/ui/button";
import type { WrittenText } from "@/lib/api/client";
import { useDownloadText } from "@/lib/api/texts";
import { goToCard } from "@/lib/go-to";

/** Ways to take an approved letter to where it's needed. */
export function Exports({ applicationId, letter }: { applicationId: string; letter: WrittenText }) {
  return (
    <FileButtons download={useDownloadText(letter.id)} text={letter.body}>
      <Button size="sm" variant="ghost" onClick={() => goToCard("pack")}>
        <Files aria-hidden="true" />
        See what goes with it
      </Button>
      <DesignLink applicationId={applicationId} show="letter" />
    </FileButtons>
  );
}
