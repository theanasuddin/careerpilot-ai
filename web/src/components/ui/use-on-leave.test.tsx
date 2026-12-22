import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Activity, useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { useOnLeave } from "./use-on-leave";

function Page() {
  const [open, setOpen] = useState(false);
  useOnLeave(() => setOpen(false));
  return (
    <>
      <button onClick={() => setOpen(true)}>Open</button>
      {open ? <p>The dialog</p> : null}
      <input aria-label="Name" />
    </>
  );
}

// What Next does with a page when another one takes its place.
function App({ page }: { page: "this" | "another" }) {
  return (
    <Activity mode={page === "this" ? "visible" : "hidden"}>
      <Page />
    </Activity>
  );
}

afterEach(cleanup);

describe("useOnLeave", () => {
  it("puts things back when the page is left, and keeps what was typed", () => {
    const { rerender } = render(<App page="this" />);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Aino" } });
    fireEvent.click(screen.getByText("Open"));
    expect(screen.queryByText("The dialog")).not.toBeNull();

    rerender(<App page="another" />);
    rerender(<App page="this" />);
    expect(screen.queryByText("The dialog")).toBeNull();
    expect(screen.getByLabelText<HTMLInputElement>("Name").value).toBe("Aino");
  });
});
