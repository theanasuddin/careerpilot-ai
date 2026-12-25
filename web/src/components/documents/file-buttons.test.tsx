import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { useDownloadCv } from "@/lib/api/cvs";
import { saveFile } from "@/lib/save-file";

import { FileButtons } from "./file-buttons";

const get = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ GET: get }) }));
vi.mock("@/lib/save-file", () => ({ saveFile: vi.fn() }));

function Cv({ applicationId }: { applicationId: string | null }) {
  return <FileButtons download={useDownloadCv(applicationId)} />;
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
  ["Download PDF", "pdf"],
  ["Download for Word", "word"],
  ["Download LaTeX", "latex"],
])("saves a CV with “%s”", async (name, format) => {
  const blob = new Blob(["x"]);
  const headers = { "content-disposition": "attachment; filename*=UTF-8''Mira-Lind-CV.pdf" };
  get.mockResolvedValue({ data: blob, response: new Response(null, { headers }) });
  show(null);
  fireEvent.click(screen.getByRole("button", { name }));
  await waitFor(() => expect(saveFile).toHaveBeenCalledExactlyOnceWith(blob, "Mira-Lind-CV.pdf"));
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
