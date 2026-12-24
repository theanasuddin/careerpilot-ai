export type FileFormat = "pdf" | "word" | "latex";

const ENDINGS: Record<FileFormat, string> = { pdf: "pdf", word: "docx", latex: "tex" };

/** Hands the browser a file to save. */
export function saveFile(file: Blob, name: string): void {
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  // Safari reads the file a moment after the click.
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

/** "Mira Lind, CV.pdf" */
export function fileName(name: string, format: FileFormat): string {
  return `${name}.${ENDINGS[format]}`;
}
