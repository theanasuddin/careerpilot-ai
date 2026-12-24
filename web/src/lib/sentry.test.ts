import { describe, expect, it } from "vitest";

import { onlyWhatHelps, withoutQuotes } from "./sentry";

describe("withoutQuotes", () => {
  it.each([
    "Cannot read properties of undefined (reading 'title')",
    "'x.map' is not a function",
    "Can't read the model's answer",
  ])("keeps names from our code: %s", (message) => {
    expect(withoutQuotes(message)).toBe(message);
  });

  it.each([
    [`No place for 'Anna Virtanen' in "rows"`, `No place for '…' in "rows"`],
    [`Unexpected token 'D', "Dear Anna, "... is not valid JSON`, `Unexpected token 'D', "…"... is not valid JSON`],
    ["Can't find `anna@example.com`", "Can't find `…`"],
    ["Not a date\nAnna, born in 1990", "Not a date"],
  ])("leaves out what may be about someone: %s", (message, left) => {
    expect(withoutQuotes(message)).toBe(left);
  });
});

it("tells Sentry what broke and on which kind of page, and nothing about the person", () => {
  const event = onlyWhatHelps({
    type: undefined,
    event_id: "1",
    user: { ip_address: "192.0.2.1", email: "anna@example.com" },
    request: {
      url: "https://careerpilot.example/applications/5f0c1c2e-8a43-4c55-9d3e-1b2a3c4d5e6f/cv?for=anna#anna",
      headers: { Referer: "https://mail.example/anna" },
      cookies: { "cp-demo": "anna" },
    },
    contexts: { nextjs: { request_path: "/applications?q=anna" } },
    extra: { letter: "Dear Anna" },
    breadcrumbs: [{ message: "Pressed Move Anna's card" }],
    exception: {
      values: [
        { type: "SyntaxError", value: "Unexpected 'Dear Anna'" },
        { type: "TypeError", value: "No 'title'", stacktrace: { frames: [{ filename: "a.js", lineno: 1 }] } },
      ],
    },
  });
  expect(event).toEqual({
    event_id: "1",
    request: { url: "https://careerpilot.example/applications/:id/cv" },
    user: { geo: {} },
    exception: {
      values: [
        { type: "SyntaxError", value: "Unexpected '…'" },
        { type: "TypeError", value: "No 'title'", stacktrace: { frames: [{ filename: "a.js", lineno: 1 }] } },
      ],
    },
  });
});
