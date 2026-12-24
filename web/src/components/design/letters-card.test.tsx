import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DesignPage, Ink } from "@/lib/api/client";
import { useDesign } from "@/lib/api/design";
import { DESIGN_PAGE } from "@/lib/design.fixture";
import { SHEET } from "@/lib/ink";

import { LettersCard } from "./letters-card";

const api = { GET: vi.fn(), PUT: vi.fn(), DELETE: vi.fn() };
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));
const photo = { signatureOn: vi.fn() };
vi.mock("@/lib/photo", () => ({ signatureOn: (file: File) => photo.signatureOn(file) }));

const says = (data: unknown, status = 200) => ({ data, response: new Response(null, { status }) });
const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });
const signature = () => screen.queryByRole("img", { name: "Your signature" });
const SQUARE: Ink = { width: 1000, height: 500, shapes: [[0, 0, 1000, 0, 1000, 500, 0, 500]] };
const set = vi.fn();

function Card() {
  const { data } = useDesign();
  return data ? <LettersCard page={data} design={{ ...data.styles.classic!, signature: false }} set={set} /> : null;
}

async function show(page: Partial<DesignPage> = {}) {
  api.GET.mockResolvedValue(says({ ...DESIGN_PAGE, ...page }));
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Card />
    </QueryClientProvider>,
  );
  await screen.findByRole("region", { name: "Your letters" });
}

function pick(name: string) {
  const input = document.querySelector('input[type="file"]')!;
  fireEvent.change(input, { target: { files: [new File(["…"], name)] } });
}

beforeEach(() => {
  vi.clearAllMocks();
  api.PUT.mockImplementation((_: string, { body }: { body: Ink }) => Promise.resolve(says(body)));
  api.DELETE.mockResolvedValue(says(undefined, 204));
  // The parts of a browser that jsdom doesn't have.
  Element.prototype.setPointerCapture = vi.fn();
  const sheet = { left: 0, top: 0, ...SHEET } as DOMRect;
  vi.spyOn(SVGElement.prototype, "getBoundingClientRect").mockReturnValue(sheet);
});
afterEach(cleanup);

describe("LettersCard", () => {
  it("keeps what someone draws", async () => {
    await show();
    button("Add your signature").focus();
    fireEvent.click(button("Add your signature"));
    expect(button("Use it").disabled).toBe(true);

    const sheet = screen.getByRole("img", { name: "A sheet of paper to sign on" });
    const at = (clientX: number) => ({ clientX, clientY: 100, pointerId: 1 });
    for (const from of [100, 300]) {
      fireEvent.pointerDown(sheet, at(from));
      // A second finger doesn't draw.
      fireEvent.pointerDown(sheet, { clientX: 500, clientY: 10, pointerId: 2 });
      for (const way of [30, 60, 90]) fireEvent.pointerMove(sheet, at(from + way));
      fireEvent.pointerUp(sheet, at(from + 90));
    }
    fireEvent.click(button("Undo"));
    fireEvent.click(button("Use it"));

    await waitFor(() => expect(signature()).toBeTruthy());
    const [path, { body }] = api.PUT.mock.lastCall as [string, { body: Ink }];
    expect(path).toBe("/design/signature");
    expect(body.shapes).toHaveLength(1);
    // From 100 to 190 is 90 of the 560 units that stand for 4,000 steps, and the pen has a width.
    expect(body.width).toBeGreaterThan(640);
    expect(body.width).toBeLessThan(700);
    expect(set).toHaveBeenLastCalledWith("signature", true);
    expect(screen.queryByRole("dialog")).toBeNull();
    await waitFor(() => expect(document.activeElement).toBe(button("Change it")));
  });

  it("takes one from a picture, and says when there's none on it", async () => {
    await show();
    fireEvent.click(button("Add your signature"));
    photo.signatureOn.mockResolvedValueOnce(null);
    pick("cat.jpg");
    expect((await screen.findByRole("alert")).textContent).toMatch(/^We can't find a signature in that picture/);
    photo.signatureOn.mockRejectedValueOnce(new Error("no picture"));
    pick("letter.docx");
    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/^That's not a picture we can open/));
    expect(button("Use it").disabled).toBe(true);

    photo.signatureOn.mockResolvedValueOnce([[[100, 50], [240, 50], [240, 120], [100, 120]]]);
    pick("signature.png");
    await waitFor(() => expect(button("Use it").disabled).toBe(false));
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.click(button("Use it"));
    await waitFor(() => expect(api.PUT).toHaveBeenCalledExactlyOnceWith("/design/signature", { body: SQUARE }));
  });

  it("deletes it, and brings it back", async () => {
    await show({ signature: SQUARE });
    fireEvent.click(button("Delete it"));
    expect(await screen.findByText("Your signature is deleted.")).toBeTruthy();
    expect(signature()).toBeNull();
    expect(set).toHaveBeenLastCalledWith("signature", false);
    expect(document.activeElement).toBe(button("Add your signature"));

    fireEvent.click(button("Undo"));
    await waitFor(() => expect(signature()).toBeTruthy());
    expect(api.PUT).toHaveBeenCalledExactlyOnceWith("/design/signature", { body: SQUARE });
    expect(set).toHaveBeenLastCalledWith("signature", true);
    expect(screen.queryByText("Your signature is deleted.")).toBeNull();
  });

  it("only leaves room for one if they'd rather sign on paper", async () => {
    await show();
    fireEvent.click(screen.getByRole("switch", { name: "Signature" }));
    expect(set).toHaveBeenLastCalledWith("signature", true);
    expect(api.PUT).not.toHaveBeenCalled();
  });
});
