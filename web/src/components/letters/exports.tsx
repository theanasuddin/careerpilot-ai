"use client";

import { Files, LoaderCircle } from "lucide-react";

import { DesignLink } from "@/components/design/design-link";
import { FileButtons } from "@/components/documents/file-buttons";
import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import type { WrittenText } from "@/lib/api/client";
import { useDownloadText, useDownloadWithCv } from "@/lib/api/texts";
import { applicationName, letterName } from "@/lib/letters";

/** Ways to take an approved letter to where it's needed. */
export function Exports({
  applicationId,
  letter,
  person,
  company,
}: {
  applicationId: string;
  letter: WrittenText;
  person: string | null;
  company: string;
}) {
  const download = useDownloadText(letter.id, letterName(person, company));
  const both = useDownloadWithCv(letter.id, applicationName(person, company));
  return (
    <div className="space-y-2">
      <FileButtons primary download={download} text={letter.body}>
        <Button size="sm" variant="ghost" disabled={both.isPending} onClick={() => both.mutate()}>
          {both.isPending ? (
            <LoaderCircle className="animate-spin" aria-hidden="true" />
          ) : (
            <Files aria-hidden="true" />
          )}
          Letter and CV in one PDF
        </Button>
        <DesignLink applicationId={applicationId} show="letter" />
      </FileButtons>
      <Problem error={both.error} />
    </div>
  );
}
