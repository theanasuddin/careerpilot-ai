import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { useDownloadCv } from "@/lib/api/cvs";
import { saveFile } from "@/lib/save-file";

import { FileButtons } from "./file-buttons";

const get = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ GET: get }) }));
vi.mock("@/lib/save-file", async (original) => ({
  ...(await original<typeof import("@/lib/save-file")>()),
  saveFile: vi.fn(),
}));

function Cv({ applicationId }: { applicationId: string | null }) {
  return <FileButtons download={useDownloadCv(applicationId, "Mira Lind, CV")} />;
}
const show = (applicationId: string | null) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Cv applicationId={applicationId} />
    </QueryClientProvider>,
  );

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

it.each([
  ["Download PDF", "pdf", "Mira Lind, CV.pdf"],
  ["Download for Word", "word", "Mira Lind, CV.docx"],
  ["Download LaTeX", "latex", "Mira Lind, CV.tex"],
])("saves a CV with “%s”", async (name, format, file) => {
  const blob = new Blob(["x"]);
  get.mockResolvedValue({ data: blob, response: new Response() });
  show(null);
  fireEvent.click(screen.getByRole("button", { name }));
  await waitFor(() => expect(saveFile).toHaveBeenCalledExactlyOnceWith(blob, file));
  expect(get).toHaveBeenCalledExactlyOnceWith("/profile/cv/{format}", {
    params: { path: { format } },
    parseAs: "blob",
  });
});

it("says why a file didn't come", async () => {
  const error = { code: "not_set", message: "We couldn't make a PDF of this, and we've been told why." };
  get.mockResolvedValue({ error: { error }, response: new Response(null, { status: 500 }) });
  show("b");
  fireEvent.click(screen.getByRole("button", { name: "Download PDF" }));
  expect(await screen.findByText(error.message)).toBeTruthy();
  expect(saveFile).not.toHaveBeenCalled();
});
