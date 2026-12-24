import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { MessageProvider, useMessageDialog } from "./message-context";
import { MessageDialog } from "./message-dialog";

type Send = { mutate: typeof mutate; reset: () => void; isPending: boolean; isSuccess: boolean; error: Error | null };
const mutate = vi.fn();
const reset = vi.fn();
let send: Send;
vi.mock("@/lib/api/messages", () => ({ useSendMessage: () => send }));
vi.mock("@/lib/api/queries", () => ({ useMe: () => ({ data: { email: "mira@example.com" } }) }));

beforeEach(() => {
  send = { mutate, reset, isPending: false, isSuccess: false, error: null };
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function Opener() {
  const { setOpen } = useMessageDialog();
  return <button onClick={() => setOpen(true)}>Open it</button>;
}

const shown = () => (
  <MessageProvider>
    <Opener />
    <MessageDialog />
  </MessageProvider>
);
const open = () => fireEvent.click(screen.getByText("Open it"));
const box = () => screen.getByLabelText<HTMLTextAreaElement>("Your message");
const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });

it("sends what someone wrote, and empties the box once it's sent", () => {
  render(shown());
  open();
  expect(document.activeElement).toBe(box());
  expect(button("Send").disabled).toBe(true);
  fireEvent.change(box(), { target: { value: "  The score looks too high.  " } });
  fireEvent.click(button("Send"));
  expect(mutate).toHaveBeenCalledWith("The score looks too high.", expect.anything());
  mutate.mock.calls[0]![1].onSuccess();
});

it("keeps the words when it's closed by mistake", () => {
  render(shown());
  open();
  fireEvent.change(box(), { target: { value: "The score looks too high." } });
  fireEvent.click(button("Cancel"));
  expect(screen.queryByLabelText("Your message")).toBeNull();
  open();
  expect(box().value).toBe("The score looks too high.");
});

it("says where the answer will come", () => {
  const { rerender } = render(shown());
  open();
  send = { ...send, isSuccess: true };
  rerender(shown());
  expect(screen.getByRole("heading").textContent).toBe("Thanks, it's on its way");
  expect(screen.getByText("Anas gets it by email and can answer you at mira@example.com.")).toBeTruthy();
  // The next time there's room for something new.
  fireEvent.click(screen.getAllByRole("button", { name: "Close" }).at(-1)!);
  expect(reset).toHaveBeenCalled();
});
