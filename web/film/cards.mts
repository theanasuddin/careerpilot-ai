/** What's in the film besides the app: a title, the words under the picture, and where to find it. */
import type { Browser, Page } from "@playwright/test";

export const SITE = "careerpilot-fi.vercel.app";
export const FRAME = { width: 1920, height: 1080 };
/** The strip under the picture. */
export const STRIP = 96;
export const FONTS = { sans: "Inter", mono: "JetBrains Mono" };
/** Browsers take a film of this size for one with the colours of HD television (BT.709). Left to
 * itself, ffmpeg stores them in the older way, and our red turns orange. */
export const COLORS = {
  // Without the flags it rounds down, and black turns a little green.
  filter: "scale=out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int",
  tags: ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1"],
};

const MARK = `<svg viewBox="0 0 32 32"><circle cx="16" cy="16" r="14" fill="none" stroke="#fff" stroke-opacity=".25" stroke-width="1.5"/>
  <path d="M24 8 18.2 18.2 8 24 13.8 13.8Z" fill="#ff2d2d"/><circle cx="16" cy="16" r="1.6" fill="#fff"/></svg>`;

const STYLE = `
  * { box-sizing: border-box; margin: 0 }
  body { color: #fff; font: 34px/1.4 ${FONTS.sans}, sans-serif; -webkit-font-smoothing: antialiased }
  .card { position: relative; display: grid; place-content: center; justify-items: center; height: 1080px; text-align: center;
    background: radial-gradient(900px 620px at 50% 42%, #ff2d2d1f, transparent 70%), #0f0f0f }
  .card svg { width: 132px }
  h1 { font-size: 104px; font-weight: 700; letter-spacing: -.03em; line-height: 1.1 }
  .card p { color: #a0a0a0 }
  .frame { position: absolute; inset: 150px 260px }
  .frame i { position: absolute; background: #ff2d2d80 }
  .frame i:nth-child(-n+2) { left: -64px; right: -64px; height: 2px; mask: linear-gradient(90deg, #0000, #000 128px calc(100% - 128px), #0000) }
  .frame i:nth-child(n+3) { top: -64px; bottom: -64px; width: 2px; mask: linear-gradient(#0000, #000 128px calc(100% - 128px), #0000) }
  .strip { display: flex; align-items: center; height: ${STRIP}px; padding: 0 48px }
  .strip b { width: 3px; height: 36px; margin-right: 24px; background: #ff2d2d }
  .back { justify-content: flex-end; margin-top: ${FRAME.height - STRIP}px; border-top: 1px solid #262626; background: #0b0b0b; color: #8a8a8a; font-size: 24px }`;

const HAIRLINES = `<div class="frame"><i style="top:0"></i><i style="bottom:0"></i><i style="left:0"></i><i style="right:0"></i></div>`;

export const TITLE = `<div class="card">${HAIRLINES}${MARK}<h1 style="margin-top:36px">CareerPilot</h1>
  <p style="margin-top:20px;font-size:44px">Find the jobs worth applying to</p></div>`;

export const END = `<div class="card">${HAIRLINES}${MARK}<h1 style="margin-top:36px;font-size:76px">Try it without an account</h1>
  <p style="margin-top:22px;font-size:46px;color:#fff">${SITE}/demo</p>
  <p style="margin-top:56px;font-size:30px">Built by Anas Uddin with Next.js, FastAPI, Postgres and open models</p>
  <p style="margin-top:8px;font-size:30px">Source code: github.com/theanasuddin/careerpilot-ai</p></div>`;

/** A still of the film with a button to play it. */
export const cover = (still: string) => `<style>${STYLE}
  .card { height: 840px } .frame { inset: 60px 160px }
  .frame i:nth-child(-n+2) { left: -100px; right: -100px } .frame i:nth-child(n+3) { top: -60px; bottom: -60px }
  img { width: 1280px; border-radius: 14px; box-shadow: 0 0 0 1px #262626 }
  .play { position: absolute; inset: 0; margin: auto; width: 132px !important; filter: drop-shadow(0 8px 28px #000c) }</style>
  <div class="card"><img src="${still}">${HAIRLINES}<svg class="play" viewBox="0 0 48 48"><circle cx="24" cy="24" r="24" fill="#d41f1f"/>
  <path d="M19.5 15.6v16.8L33.4 24Z" fill="#fff" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg></div>`;

/** The part of the frame that stays the same from the first scene to the last. */
export const BACK = `<div class="strip back">${SITE}</div>`;

export const line = (text: string) => `<div class="strip"><b></b>${text}</div>`;

/** The fonts that this computer doesn't have. A browser takes another one and says nothing. */
export function missing(page: Page): Promise<string[]> {
  return page.evaluate((fonts) => {
    const pen = document.createElement("canvas").getContext("2d")!;
    const width = (font: string) => {
      pen.font = `40px ${font}`;
      return pen.measureText("Mild weather in Tampere, 24 December").width;
    };
    return fonts.filter((font) => width(`"${font}", serif`) === width("serif"));
  }, Object.values(FONTS));
}

export async function draw(browser: Browser, cards: Record<string, string>, folder: string): Promise<void> {
  const page = await browser.newPage({ viewport: FRAME });
  for (const [name, html] of Object.entries(cards)) {
    await page.setContent(`<style>${STYLE}</style>${html}`);
    await page.locator("body > div").screenshot({ path: `${folder}/${name}.png`, omitBackground: true });
  }
  await page.close();
}
