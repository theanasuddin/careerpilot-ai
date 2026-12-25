import { describe, expect, it } from "vitest";

import { GET, POST } from "./route";

async function share(parts: Record<string, string | Blob>) {
  const body = new FormData();
  for (const [name, value] of Object.entries(parts)) body.append(name, value);
  const request = { formData: () => Promise.resolve(body) } as unknown as Request;
  const { status, headers } = await POST(request);
  expect(status).toBe(303);
  return headers.get("Location");
}

describe("what a phone shares before the app has a worker", () => {
  it("goes on as words in the address", async () => {
    expect(await share({ title: "Backend Developer ", text: "", url: "https://example.fi/1?a=b" })).toBe(
      "/jobs/add?title=Backend+Developer&url=https%3A%2F%2Fexample.fi%2F1%3Fa%3Db",
    );
  });

  it("is lost when it's a file or too long", async () => {
    expect(await share({ title: "", files: new Blob(["dots"]) })).toBe("/jobs/add?lost=1");
    expect(await share({ text: "We build software. ".repeat(300) })).toBe("/jobs/add?lost=1");
    const broken = { formData: () => Promise.reject(new TypeError("not a form")) } as unknown as Request;
    expect((await POST(broken)).headers.get("Location")).toBe("/jobs/add?lost=1");
  });

  it("leads to the page itself when someone opens it", () => {
    expect(GET().headers.get("Location")).toBe("/jobs/add");
  });
});
