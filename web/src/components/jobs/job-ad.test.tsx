import { describe, expect, it } from "vitest";

import { cleanAd } from "./job-ad";

describe("cleanAd", () => {
  it("keeps the ad's structure and opens links in a new tab", () => {
    const html = cleanAd('<h2>About</h2><p>Hi <a href="https://wolt.com">there</a></p><ul><li>Go</li></ul>');

    expect(html).toBe(
      '<h2>About</h2><p>Hi <a href="https://wolt.com" target="_blank" rel="noopener noreferrer nofollow">there</a></p><ul><li>Go</li></ul>',
    );
  });

  it("drops scripts, images, styles and script links", () => {
    const html = cleanAd(
      '<p style="color:red" onclick="steal()">Text</p><script>alert(1)</script><img src=x onerror=alert(1)><a href="javascript:alert(1)">x</a>',
    );

    expect(html).not.toMatch(/script|onclick|onerror|style|img|javascript/);
    expect(html).toContain("<p>Text</p>");
  });
});
