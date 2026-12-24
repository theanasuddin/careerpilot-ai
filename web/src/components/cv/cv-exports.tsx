"use client";

import { DesignLink } from "@/components/design/design-link";
import { FileButtons } from "@/components/documents/file-buttons";
import { useDownloadCv } from "@/lib/api/cvs";

/** Ways to take the CV for a job along. */
export function CvExports({ applicationId, name }: { applicationId: string; name: string }) {
  return (
    <FileButtons download={useDownloadCv(applicationId, name)}>
      <DesignLink applicationId={applicationId} show="cv" />
    </FileButtons>
  );
}
