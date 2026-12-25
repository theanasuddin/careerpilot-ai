/** What people see when someone shares a page, and at the top of the README. */
import { mark, RED } from "./mark.mts";

/** The app's own colours. */
const DARK = { fill: "#0f0f0f", surface: "#161616", line: "#262626", text: "#fff", muted: "#a0a0a0", good: "#4ade80", glow: ".06" };
const LIGHT = { fill: "#f5f5f5", surface: "#fff", line: "#dcdcdc", text: "#000", muted: "#5f5f5f", good: "#15803d", glow: ".9" };
type Colours = typeof DARK;

const style = (c: Colours) => `
  * { box-sizing: border-box; margin: 0 }
  body { background: ${c.fill}; color: ${c.text}; font-family: Inter, sans-serif; -webkit-font-smoothing: antialiased }
  .picture { position: relative; overflow: hidden; background: ${c.fill} }
  .glow { position: absolute; left: 60px; top: -60px; width: 420px; height: 420px; border-radius: 50%;
    background: rgb(255 255 255 / ${c.glow}); filter: blur(110px) }
  .left { position: absolute; left: 76px; top: 72px; bottom: 72px; width: 590px; display: flex; flex-direction: column }
  .logo { display: flex; align-items: center; gap: 14px; font-size: 30px; font-weight: 600; letter-spacing: -.02em }
  .logo svg { width: 48px; height: 48px }
  h1 { margin-top: auto; font-size: 68px; line-height: 1.04; letter-spacing: -.035em; font-weight: 700; white-space: nowrap }
  .sub { margin: 28px 0 auto; font-size: 27px; line-height: 1.42; color: ${c.muted} }
  .frame { position: absolute; right: 76px; top: 50%; width: 400px; translate: 0 -50% }
  .frame i { position: absolute; background: ${RED}99 }
  .frame i:nth-child(-n+2) { left: -56px; right: -56px; height: 2px; mask: linear-gradient(90deg, #0000, #000 90px calc(100% - 90px), #0000) }
  .frame i:nth-child(n+3) { top: -56px; bottom: -56px; width: 2px; mask: linear-gradient(#0000, #000 90px calc(100% - 90px), #0000) }
  .card { margin: 12px; padding: 28px; border-radius: 18px; background: ${c.surface}; box-shadow: 0 0 0 1.5px ${c.line} }
  .job { display: flex; justify-content: space-between; gap: 16px }
  .job + .job { margin-top: 20px; padding-top: 20px; border-top: 1.5px solid ${c.line} }
  .job b { display: block; font-size: 23px; font-weight: 600; line-height: 1.25; letter-spacing: -.01em }
  .job span { display: block; margin-top: 6px; font-size: 18px; color: ${c.muted} }
  .job div + div { text-align: right }
  .job div + div b { font-size: 34px; line-height: 1; letter-spacing: -.03em; font-weight: 700 }
  .job.large div + div b { font-size: 60px; line-height: .9 }
  .job.large div + div span { margin-top: 10px; color: ${c.text}; font-weight: 500 }
  ul { list-style: none; display: grid; gap: 15px; margin-top: 22px; padding: 22px 0 0; border-top: 1.5px solid ${c.line}; font-size: 19px }
  li { display: grid; grid-template-columns: 22px 1fr; gap: 12px; align-items: center }
  li svg { width: 22px; height: 22px; fill: none; stroke: ${c.good}; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round }
  li.lacks { color: ${c.muted} }
  li.lacks svg { stroke: ${c.muted} }`;

const LINES = `<i style="top:0"></i><i style="bottom:0"></i><i style="left:0"></i><i style="right:0"></i>`;

const job = (title: string, where: string, score: string, word: string, large = "") =>
  `<div class="job ${large}"><div><b>${title}</b><span>${where}</span></div><div><b>${score}</b><span>${word}</span></div></div>`;

/** Why a job fits, the way its page says it. */
const REASONS = `${job("Backend Developer<br>(Python)", "Kaarnavene Labs, Tampere", "91", "Strong", "large")}<ul>
  <li><svg viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5"/></svg>Python, FastAPI, PostgreSQL</li>
  <li><svg viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5"/></svg>The team works in English</li>
  <li class="lacks"><svg viewBox="0 0 24 24"><path d="M5 12h14"/></svg>Redis isn't on your CV</li></ul>`;

/** Her picks for a day. All three employers are made up, like Mira. */
const PICKS = [
  job("Backend Developer", "Kaarnavene Labs, Tampere", "91", "Strong"),
  job("Backend Engineer", "Suopursu Systems, Helsinki", "86", "Strong"),
  job("Python Developer", "Pikkulokki Logistics, Turku", "78", "Strong"),
].join("");

/** A headline on the left and a card out of the app on the right. */
function shared(c: Colours, size: [number, number], headline: string, says: string, card: string): string {
  const [width, height] = size;
  return `<style>${style(c)}</style><div class="picture" style="width:${width}px;height:${height}px"><div class="glow"></div>
    <div class="left"><div class="logo">${mark({ line: c.text })}Landswell</div><h1>${headline}</h1><p class="sub">${says}</p></div>
    <div class="frame">${LINES}<div class="card">${card}</div></div></div>`;
}

const HOME: [string, string, string] = [
  "Find the jobs<br>worth applying to",
  "Software, data and AI roles in Finland and Europe, scored against your CV.",
  REASONS,
];
/** The size that every network takes, and the one that GitHub asks for. */
const SHARED: [number, number] = [1200, 630];
const ON_GITHUB: [number, number] = [1280, 640];

/** A long swell with the name on it. */
function banner(c: Colours): string {
  const line = `M0 236 H420 C620 236 640 96 800 96 C960 96 980 236 1180 236 H1600`;
  return `<style>${style(c)}
    .banner { display: grid; justify-items: center; align-content: end; padding-bottom: 54px; text-align: center }
    .banner > svg { position: absolute; inset: 0; width: 1600px; height: 460px }
    .banner h1 { position: relative; margin: 0; font-size: 76px }
    .banner p { position: relative; margin-top: 14px; font-size: 28px; color: ${c.muted} }</style>
    <div class="picture banner" style="width:1600px;height:460px"><div class="glow" style="left:590px;top:-120px"></div>
    <svg viewBox="0 0 1600 460" fill="none"><defs><linearGradient id="fade"><stop stop-color="${c.text}" stop-opacity="0"/>
      <stop offset=".3" stop-color="${c.text}"/><stop offset=".7" stop-color="${c.text}"/><stop offset="1" stop-color="${c.text}" stop-opacity="0"/>
      </linearGradient></defs><path d="${line}" stroke="url(#fade)" stroke-width="5"/><circle cx="800" cy="48" r="17" fill="${RED}"/></svg>
    <h1>Landswell</h1><p>Finds the jobs worth applying to, and helps you write the application</p></div>`;
}

/** Where each picture goes, from the top of the repository. */
export const PICTURES: Record<string, string> = {
  "web/src/app/opengraph-image.png": shared(DARK, SHARED, ...HOME),
  "web/src/app/demo/opengraph-image.png": shared(
    DARK,
    SHARED,
    "Look around<br>as Mira",
    "A made-up job search over real jobs. It's yours for a day, and you need no account.",
    PICKS,
  ),
  "docs/images/social.png": shared(DARK, ON_GITHUB, ...HOME),
  "docs/images/banner-dark.png": banner(DARK),
  "docs/images/banner-light.png": banner(LIGHT),
};
