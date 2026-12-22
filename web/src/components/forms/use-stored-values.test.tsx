import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useForm } from "react-hook-form";
import { afterEach, describe, expect, it } from "vitest";

import { useStoredValues } from "./use-stored-values";

type Values = { name: string; city: string };

function Form({ stored }: { stored: Values }) {
  const { register, reset, formState } = useForm<Values>({ defaultValues: stored });
  useStoredValues(reset, stored);
  return (
    <form>
      <input aria-label="Name" {...register("name")} />
      <input aria-label="City" {...register("city")} />
      <button type="button" onClick={() => reset()}>
        Discard
      </button>
      <output>{formState.isDirty ? "changed" : "same"}</output>
    </form>
  );
}

const valueOf = (label: string) => screen.getByLabelText<HTMLInputElement>(label).value;
const status = () => screen.getByRole("status").textContent;

afterEach(cleanup);

describe("useStoredValues", () => {
  it("shows what was stored somewhere else", async () => {
    const { rerender } = render(<Form stored={{ name: "", city: "" }} />);
    await act(async () => rerender(<Form stored={{ name: "Aino", city: "Tampere" }} />));
    expect([valueOf("Name"), valueOf("City"), status()]).toEqual(["Aino", "Tampere", "same"]);
  });

  it("keeps unsaved typing, which can still be saved or thrown away", async () => {
    const { rerender } = render(<Form stored={{ name: "Aino", city: "Tampere" }} />);
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "Oulu" } });
    await act(async () => rerender(<Form stored={{ name: "Aino Esimerkki", city: "Turku" }} />));
    expect([valueOf("Name"), valueOf("City"), status()]).toEqual(["Aino Esimerkki", "Oulu", "changed"]);

    fireEvent.click(screen.getByText("Discard"));
    expect([valueOf("City"), status()]).toEqual(["Turku", "same"]);
  });
});
