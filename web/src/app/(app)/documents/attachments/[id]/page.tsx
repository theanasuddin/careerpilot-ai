import type { Metadata } from "next";
import { Suspense } from "react";

import { AttachmentView } from "@/components/attachments/attachment-view";

export const metadata: Metadata = { title: "Document" };

// Like a job page, this one depends on its ID, so it renders per request.
export const instant = false;

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ for?: string | string[] }> };

async function AttachmentFromParams({ params, searchParams }: Props) {
  const { id } = await params;
  const { for: application } = await searchParams;
  // It becomes part of a link, so nothing else may stand there.
  const applicationId = typeof application === "string" && /^[\da-f-]{36}$/i.test(application) ? application : undefined;
  return <AttachmentView id={id} applicationId={applicationId} />;
}

export default function AttachmentPage(props: Props) {
  return (
    <Suspense>
      <AttachmentFromParams {...props} />
    </Suspense>
  );
}
