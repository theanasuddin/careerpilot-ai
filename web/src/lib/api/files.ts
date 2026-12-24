import { saveFile } from "@/lib/save-file";

import { call, type FetchResult } from "./errors";

export type FileFormat = "pdf" | "word" | "latex";

/** What the API calls a file, in the language that it's written in: "Mira Lind, cover letter, Tulva.pdf". */
function nameOf({ headers }: Response): string {
  const [, name = ""] = /filename\*=UTF-8''(.+)$/.exec(headers.get("content-disposition") ?? "") ?? [];
  return decodeURIComponent(name);
}

/** Asks for a file, and hands it to the browser under the name it comes with. */
export async function download(request: Promise<FetchResult<unknown>>): Promise<void> {
  const file = await call(request);
  saveFile(file as Blob, nameOf((await request).response));
}
