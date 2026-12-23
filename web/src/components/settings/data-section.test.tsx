import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { deleteAccount } from "@/lib/auth";
import { ApiError } from "@/lib/api/errors";
import { saveFile } from "@/lib/save-file";

import { DataSection } from "./data-section";

const get = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ GET: get }) }));
vi.mock("@/lib/auth", () => ({ deleteAccount: vi.fn() }));
vi.mock("@/lib/save-file", () => ({ saveFile: vi.fn() }));

function show(inDemo = false) {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <DataSection inDemo={inDemo} />
    </QueryClientProvider>,
  );
}
const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("DataSection", () => {
  it("saves everything as a file", async () => {
    get.mockResolvedValue({ data: { profiles: [{ full_name: "Mira Lind" }] }, response: new Response() });
    show();
    fireEvent.click(button("Download"));
    await waitFor(() => expect(saveFile).toHaveBeenCalledOnce());
    const [file, name] = vi.mocked(saveFile).mock.calls[0]!;
    expect(name).toMatch(/^careerpilot-\d{4}-\d{2}-\d{2}\.json$/);
    expect(JSON.parse(await file.text())).toEqual({ profiles: [{ full_name: "Mira Lind" }] });
    expect(get).toHaveBeenCalledExactlyOnceWith("/me/export");
  });

  it("deletes the account only for someone who types the word", async () => {
    vi.mocked(deleteAccount).mockResolvedValue();
    show();
    fireEvent.click(button("Delete account"));
    expect(button("Delete everything").disabled).toBe(true);
    const field = screen.getByLabelText('Type "delete" if you\'re sure');
    fireEvent.change(field, { target: { value: "yes" } });
    fireEvent.submit(field);
    expect(deleteAccount).not.toHaveBeenCalled();

    fireEvent.change(field, { target: { value: " Delete " } });
    fireEvent.click(button("Delete everything"));
    // The next page is on its way, so it stays busy.
    expect((await screen.findByRole("button", { name: "Deleting everything" }) as HTMLButtonElement).disabled).toBe(true);
    await waitFor(() => expect(deleteAccount).toHaveBeenCalledOnce());
  });

  it("says why it didn't work, and forgets the word when the window closes", async () => {
    vi.mocked(deleteAccount).mockRejectedValue(new ApiError(502, "storage_unavailable", "Your account is still here."));
    show();
    fireEvent.click(button("Delete account"));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "delete" } });
    fireEvent.click(button("Delete everything"));
    expect(await screen.findByText("Your account is still here.")).toBeTruthy();

    fireEvent.click(button("Keep it"));
    fireEvent.click(button("Delete account"));
    expect((screen.getByRole("textbox") as HTMLInputElement).value).toBe("");
    expect(screen.queryByText("Your account is still here.")).toBeNull();
  });

  it("has nothing to delete in the demo", () => {
    show(true);
    expect(button("Download")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Delete account" })).toBeNull();
  });
});
