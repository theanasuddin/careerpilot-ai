import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { WrittenText } from "@/lib/api/client";
import { saveFile } from "@/lib/save-file";

import { Exports } from "./exports";

const get = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ GET: get }) }));
vi.mock("@/lib/save-file", () => ({ saveFile: vi.fn() }));

beforeEach(() => {
  vi.clearAllMocks();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Exports applicationId="b" letter={{ id: "a", body: "Hello" } as WrittenText} />
    </QueryClientProvider>,
  );
});
afterEach(cleanup);
const press = () => fireEvent.click(screen.getByRole("button", { name: "Letter and CV in one PDF" }));

it("saves the letter with the CV behind it, under a name in the letter's language", async () => {
  const blob = new Blob(["x"]);
  const headers = { "content-disposition": "attachment; filename*=UTF-8''Aino%20Lumme%2C%20ans%C3%B6kan.pdf" };
  get.mockResolvedValue({ data: blob, response: new Response(null, { headers }) });
  press();
  await waitFor(() => expect(saveFile).toHaveBeenCalledExactlyOnceWith(blob, "Aino Lumme, ansökan.pdf"));
  expect(get).toHaveBeenCalledExactlyOnceWith("/texts/{text_id}/with-cv", {
    params: { path: { text_id: "a" } },
    parseAs: "blob",
  });
});

it("says why it didn't", async () => {
  const error = { code: "daily_limit", message: "That was preview or PDF number 300 today." };
  get.mockResolvedValue({ error: { error }, response: new Response(null, { status: 429 }) });
  press();
  expect(await screen.findByText(error.message)).toBeTruthy();
  expect(saveFile).not.toHaveBeenCalled();
});
