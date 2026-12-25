import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { arrivedWith, takeShared } from "./arrivals";
import { bookmarkAddress } from "./bookmark";

const LINK = "https://jobs.kaarnavene.example/ad/1";
const AD = "Kaarnavene Labs builds software for small harbours & guests. ".repeat(5).trim();

describe("the bookmark button", () => {
  const open = vi.fn(() => ({}));

  /** Runs it on someone's page, and gives what the app gets out of the address. */
  function press(page: string, before?: () => void) {
    document.documentElement.innerHTML = page;
    before?.();
    const code = decodeURIComponent(bookmarkAddress("https://landswell.example").replace(/^javascript:/, ""));
    expect(window.eval(code)).toBeUndefined();
    const [address] = open.mock.lastCall as unknown as [string];
    expect(address).toMatch(/^https:\/\/landswell\.example\/jobs\/add#/);
    return arrivedWith(new URLSearchParams(), new URL(address).hash);
  }

  beforeEach(() => {
    vi.stubGlobal("open", open);
    history.replaceState(null, "", "/ad/1?from=mail");
  });
  afterEach(() => vi.unstubAllGlobals());

  it("brings the page along, without what nobody reads", () => {
    const arrival = press(`<head><title>Backend &amp; more</title><style>p{}</style>
      <meta property="og:title" content='A "good" job'><script>steal()</script><script src="https://boards.example/embed.js"></script>
      <script type="application/ld+json">{"title":"a<b"}</script></head>
      <body onload="steal()"><h1 class="title" style="color:red">Backend &lt;Developer&gt;</h1><svg><text>x</text></svg><p>${AD.replaceAll("&", "&amp;")}</p>
      <img src="x.png"><br></body>`);
    if (arrival?.given?.kind !== "page") throw new Error("not a page");
    expect(arrival.given.url).toBe(`${location.origin}/ad/1?from=mail`);
    const { html } = arrival.given;
    expect(html).toMatch(/^<!doctype html><html><head><title>Backend &amp; more<\/title>/);
    expect(html).toContain('<meta property="og:title" content="A &quot;good&quot; job">');
    expect(html).toContain('<h1 class="title">Backend &lt;Developer>');
    expect(html).toContain('<script src="https://boards.example/embed.js"></script>');
    expect(html).toContain('<script type="application/ld+json">{"title":"a<b"}</script>');
    expect(html).toContain("harbours &amp; guests");
    for (const gone of ["steal", "<style", "style=", "<svg", "<img", "onload"]) expect(html).not.toContain(gone);
  });

  it("looks into the boxes that some sites put their ads in", () => {
    const arrival = press("<body><job-ad><span>Tampere</span></job-ad></body>", () => {
      const box = document.querySelector("job-ad")!.attachShadow({ mode: "open" });
      box.innerHTML = `<p>${AD}</p><p>In <slot></slot></p>`;
    });
    expect(arrival?.given).toMatchObject({ kind: "page", html: expect.stringMatching(/<job-ad><p>Kaarnavene.*In <slot><span>Tampere<\/span><\/slot>/) });
  });

  it("brings only what they've selected, if that's enough for an ad", () => {
    const select = (selector: string) => () => getSelection()!.selectAllChildren(document.querySelector(selector)!);
    const page = `<body><nav>Menu</nav><main><h2>Backend</h2><p>${AD}</p></main></body>`;
    expect(press(page, select("main"))).toMatchObject({
      link: `${location.origin}/ad/1?from=mail`,
      given: { kind: "text", text: expect.stringContaining("Kaarnavene"), html: `<h2>Backend</h2><p>${AD.replaceAll("&", "&amp;")}</p>` },
    });
    expect(press(page, select("nav"))?.given?.kind).toBe("page");
  });

  it("goes there itself when the browser opens no other tab", () => {
    // Tests can't watch the page go away, only that nothing breaks on the way.
    open.mockReturnValueOnce(null as unknown as object);
    expect(press("<body><p>Hello</p></body>")?.given?.kind).toBe("page");
  });
});

describe("what comes along in the address", () => {
  const arrived = (search: string, hash = "") => arrivedWith(new URLSearchParams(search), hash);

  it("is looked at right away, unless another site sent it", () => {
    const draft = `Backend Developer\n${LINK}`;
    const search = new URLSearchParams({ title: "Backend Developer", text: " ", url: LINK });
    expect(arrived(`${search}`)).toEqual({ draft, given: { kind: "text", text: draft } });
    expect(arrived(`${search}&ask=1`)).toEqual({ draft, given: undefined });
    expect(arrived("to=board")).toBeNull();
    expect(arrived("lost=1")).toEqual({ lost: true });
  });

  it("opens no link that a page has put behind the #", () => {
    const from = encodeURIComponent(LINK);
    expect(arrived("", `#from=${from}`)).toEqual({ link: LINK });
    expect(arrived("", `#from=${from}&text=${from}`)).toEqual({ draft: LINK });
    expect(arrived("", "#from=javascript:steal()&page=x")).toBeNull();
    expect(arrived("", "#main")).toBeNull();
  });
});

describe("what a phone shares", () => {
  let kept: Response | undefined;
  let installed = true;
  const share = (parts: Record<string, string | File>) => {
    const form = new FormData();
    for (const [name, value] of Object.entries(parts)) form.append(name, value);
    // jsdom's forms don't fit into a Response.
    kept = { formData: () => Promise.resolve(form) } as Response;
  };
  const picture = new File(["dots"], "Screenshot.png", { type: "image/png" });

  beforeEach(() => {
    installed = true;
    window.matchMedia = () => ({ matches: installed }) as MediaQueryList;
    vi.stubGlobal("caches", {
      open: async () => ({
        match: async () => kept,
        delete: async () => {
          kept = undefined;
        },
      }),
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("is handed out once", async () => {
    share({ title: "", text: `Look: ${LINK}`, url: "" });
    expect(await takeShared()).toMatchObject({ draft: `Look: ${LINK}`, given: { kind: "text" } });
    expect(await takeShared()).toEqual({});
  });

  it("can be a picture, or a link with one", async () => {
    share({ title: "Screenshot", files: picture });
    expect(await takeShared()).toEqual({ given: { kind: "files", files: [picture] } });
    share({ text: LINK, files: picture });
    expect(await takeShared()).toMatchObject({ given: { kind: "text", text: LINK } });
  });

  it("only comes from the installed app", async () => {
    installed = false;
    share({ text: LINK });
    expect(await takeShared()).toEqual({});
    expect(kept).toBeUndefined();
  });
});
