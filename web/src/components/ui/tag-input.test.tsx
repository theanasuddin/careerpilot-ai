import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { TagInput } from "./tag-input";

function Harness({ initial = [], max = 3 }: { initial?: string[]; max?: number }) {
  const [value, setValue] = useState<string[]>(initial);
  return (
    <>
      <label htmlFor="titles">Job titles</label>
      <TagInput
        id="titles"
        value={value}
        onChange={setValue}
        max={max}
        placeholder="Data Engineer, Backend Developer"
        itemLabel="job title"
      />
      <output data-testid="value">{JSON.stringify(value)}</output>
    </>
  );
}

function valueOf(): string[] {
  return JSON.parse(screen.getByTestId("value").textContent ?? "[]");
}

afterEach(cleanup);

describe("TagInput", () => {
  it("adds a value on Enter and skips duplicates in any case", () => {
    render(<Harness />);
    const input = screen.getByLabelText("Job titles");

    fireEvent.change(input, { target: { value: "Data Engineer" } });
    fireEvent.keyDown(input, { key: "Enter" });
    fireEvent.change(input, { target: { value: "data engineer" } });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(valueOf()).toEqual(["Data Engineer"]);
  });

  it("splits pasted lists and stops at the limit", () => {
    render(<Harness max={2} />);
    const input = screen.getByLabelText("Job titles");

    fireEvent.paste(input, { clipboardData: { getData: () => "Backend Developer, ML Engineer, Analyst" } });

    expect(valueOf()).toEqual(["Backend Developer", "ML Engineer"]);
    expect(screen.getByText("You can add up to 2. 1 not added.")).toBeTruthy();
  });

  it("removes the last value with Backspace in an empty box", () => {
    render(<Harness initial={["Tampere", "Helsinki"]} />);
    const input = screen.getByLabelText("Job titles");

    fireEvent.keyDown(input, { key: "Backspace" });

    expect(valueOf()).toEqual(["Tampere"]);
  });

  it("names each remove button after its value", () => {
    render(<Harness initial={["Tampere"]} />);

    fireEvent.click(screen.getByRole("button", { name: "Remove job title Tampere" }));

    expect(valueOf()).toEqual([]);
  });

  it("shows the examples only while the list is empty", () => {
    render(<Harness />);
    const input = screen.getByLabelText("Job titles");
    expect(input.getAttribute("placeholder")).toBe("Data Engineer, Backend Developer");

    fireEvent.change(input, { target: { value: "Data Engineer" } });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(input.getAttribute("placeholder")).toBe("Add another job title");
  });
});
