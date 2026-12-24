import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { FullProfile } from "@/lib/api/client";

import { placesFrom, Suggestions, titlesFrom } from "./suggestions";

afterEach(cleanup);

function profile(values: Partial<FullProfile>, ...jobs: [string, string | null, boolean?][]): FullProfile {
  const items = jobs.map(([title, start_date, is_current = false]) => ({ kind: "experience", title, start_date, is_current }));
  return { headline: null, city: null, country: null, items, ...values } as unknown as FullProfile;
}

describe("titlesFrom", () => {
  it("takes the latest two jobs without their level, and a short headline", () => {
    const jude = profile(
      { headline: "Data engineer" },
      ["Barista", "2015-02"],
      ["Junior Data Engineer", "2019-01"],
      ["Senior Analytics Engineer", "2022-03", true],
    );
    expect(titlesFrom(jude)).toEqual(["Analytics Engineer", "Data Engineer"]);
    expect(titlesFrom(profile({ headline: "Backend developer" }))).toEqual(["Backend developer"]);
  });

  it("leaves out a headline that isn't a title", () => {
    for (const headline of ["Data engineer who likes pipelines", "Python | SQL", "Developer at Example Oy"]) {
      expect(titlesFrom(profile({ headline }))).toEqual([]);
    }
  });
});

describe("placesFrom", () => {
  it("is where they live, and remote work", () => {
    expect(placesFrom(profile({ city: "Tampere", country: "Finland" }))).toEqual(["Tampere", "Finland", "Remote"]);
    expect(placesFrom(profile({}))).toEqual(["Remote"]);
  });
});

describe("Suggestions", () => {
  const show = (chosen: string[], onAdd = vi.fn()) => {
    render(
      <Suggestions label="places" itemLabel="place" values={["Tampere", "Remote"]} chosen={chosen} onAdd={onAdd} />,
    );
    return onAdd;
  };

  it("adds one with a press, and leaves out what's there already", () => {
    const onAdd = show(["remote"]);
    expect(screen.getAllByRole("button")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Add place Tampere" }));
    expect(onAdd).toHaveBeenCalledWith("Tampere");
  });

  it("is gone when nothing is left", () => {
    show(["Tampere", "Remote"]);
    expect(document.body.textContent).toBe("");
  });
});
