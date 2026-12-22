import type { DocumentSummary } from "@/lib/api/client";

export const MAX_FILE_BYTES = 4_000_000;
export const ACCEPTED_FILES = ".pdf,.docx";

/** What's wrong with a file, before sending it. Null when it can go. */
export function fileProblem(file: Pick<File, "name" | "size">): string | null {
  const extension = file.name.split(".").at(-1)?.toLowerCase();
  if (extension === "doc") {
    return "This is the old Word format. Save it as .docx or PDF and try again.";
  }
  if (extension !== "pdf" && extension !== "docx") return "Choose a PDF or a Word file (.docx).";
  if (file.size > MAX_FILE_BYTES) return "This file is over 4 MB. Try a smaller export.";
  if (file.size === 0) return "This file is empty.";
  return null;
}

export function fileSize(bytes: number): string {
  if (bytes < 1_000_000) return `${Math.max(1, Math.round(bytes / 1000))} KB`;
  return `${(bytes / 1_000_000).toFixed(1)} MB`;
}

type Standing = { label: string; tone: "success" | "warning" | "muted" };

/** Where a CV stands, in a few words. */
export function standing({ status, applied_at }: Pick<DocumentSummary, "status" | "applied_at">): Standing {
  switch (status) {
    case "reading":
      return { label: "Being read", tone: "muted" };
    case "waiting":
      return { label: "Waiting for a free model", tone: "warning" };
    case "ready":
      return applied_at
        ? { label: "On your profile", tone: "success" }
        : { label: "Ready for you to check", tone: "warning" };
    case "failed":
      return { label: "Not read", tone: "warning" };
    case "uploaded":
      return { label: "Not read yet", tone: "muted" };
  }
}

/** "14:05", or "tomorrow at 02:00". For when a waiting CV is tried again. */
export function clockLabel(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const time = date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return date.toDateString() === now.toDateString() ? time : `${time} tomorrow`;
}
