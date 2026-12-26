import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { Unbroken } from "./unbroken";

afterEach(cleanup);

const kept = (text: string) => {
  const { container } = render(<Unbroken text={text} />);
  // A copy of it is the same as what's there.
  expect(container.textContent).toBe(text);
  return [...container.querySelectorAll(".whitespace-nowrap")].map((each) => each.textContent);
};

it("keeps numbers on one line with what belongs to them", () => {
  expect(kept("The search took 2 s, and now it takes 300 ms.")).toEqual(["2 s", "300 ms"]);
  expect(kept("Errors fell by 40 % after 12.5 GB of logs, for € 500 or 4 500 €.")).toEqual(["40 %", "12.5 GB", "€ 500", "500 €"]);
});

it("leaves other words after a number alone", () => {
  expect(kept("I built 2 services for 80 students in 2024 and 3 more since.")).toEqual([]);
  expect(kept("No numbers here.")).toEqual([]);
});
