/**
 * Films a page picture by picture. The page's clock and its animations only move on between two
 * pictures, so the film runs smoothly however long each of them takes to make.
 */
import { spawn, type ChildProcess } from "node:child_process";
import { once } from "node:events";

import type { CDPSession, Locator, Page } from "@playwright/test";

/** What the camera sees, in the page's own pixels, and how many of the film's each one gets. */
export const STAGE = { width: 1280, height: 656, scale: 1.5 };
/** A draft shows in a minute whether the story works. */
export const FPS = process.env.DRAFT ? 5 : 30;

type Point = { x: number; y: number };
export type Line = { text: string; from: number; to: number };

const STILL = 1000 / FPS;
const clamp = (value: number, most: number) => Math.min(Math.max(value, 0), most);
const smooth = (t: number) => t * t * t * (t * (6 * t - 15) + 10);
const between = (from: number, to: number, t: number) => from + (to - from) * t;

type Stage = {
  /** Returns how far down the page is, because pictures count from its top. */
  step(passed: number, x: number, y: number): number;
  press(x: number, y: number): void;
  carry(card: HTMLElement, x: number, y: number): void;
  putDown(): void;
};
declare const stage: Stage;

/** How much faster the agent's steps come than they did. The words under them say so. */
const FASTER = 3;

/** Runs in the page: a hand to follow, the clock of the animations, and the agent's steps. */
function stagehand(faster: number) {
  const realNow = performance.now.bind(performance);
  const realFetch = window.fetch;
  // The agent's steps arrive while the film stands still. They wait here until it's their time.
  window.fetch = async (...request) => {
    const answer = await realFetch(...request);
    if (!answer.body || !answer.headers.get("content-type")?.startsWith("text/event-stream")) return answer;
    const [began, onFilm] = [realNow(), performance.now()];
    const reader = answer.body.getReader();
    const paced = new ReadableStream({
      async pull(steps) {
        const { done, value } = await reader.read();
        const early = realNow() - began - (performance.now() - onFilm) * faster;
        if (early > 0) await new Promise((go) => setTimeout(go, early));
        if (done) steps.close();
        else steps.enqueue(value);
      },
    });
    return new Response(paced, answer);
  };

  // The page goes to the agent's newest step by itself, and has to do that in the film's time too.
  const realScroll = Element.prototype.scrollIntoView;
  let scroll: { from: number; to: number; passed: number } | null = null;
  Element.prototype.scrollIntoView = function (how) {
    const from = scrollY;
    if (typeof how !== "object" || how.behavior !== "smooth") return realScroll.call(this, how);
    realScroll.call(this, { ...how, behavior: "instant" });
    scroll = { from, to: scrollY, passed: 0 };
    scrollTo({ top: from, behavior: "instant" });
  };

  const hand = document.createElement("div");
  hand.style.cssText = "position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none";
  hand.innerHTML = `<svg width="22" height="28" viewBox="0 0 22 28" style="display:block;filter:drop-shadow(0 2px 3px #0008)">
    <path d="M2 2v20l5.2-4.6 3.5 7.9 3.7-1.6-3.5-7.8h7z" fill="#fff" stroke="#000" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
  let carried: { card: HTMLElement; x: number; y: number } | null = null;
  const times = new WeakMap<Animation, number>();

  const stage: Stage = {
    step(passed, x, y) {
      if (!hand.isConnected) document.documentElement.append(hand);
      hand.style.transform = `translate(${x - 2}px, ${y - 2}px)`;
      if (carried) carried.card.style.translate = `${x - carried.x}px ${y - carried.y}px`;
      if (scroll) {
        scroll.passed += passed;
        const t = Math.min(scroll.passed / 700, 1);
        scrollTo({ top: scroll.from + (scroll.to - scroll.from) * t * t * (3 - 2 * t), behavior: "instant" });
        if (t === 1) scroll = null;
      }
      for (const animation of document.getAnimations()) {
        const time = (times.get(animation) ?? Number(animation.currentTime ?? 0)) + passed;
        times.set(animation, time);
        const end = Number(animation.effect?.getComputedTiming().endTime ?? Infinity);
        if (time >= end) animation.finish();
        else {
          animation.pause();
          animation.currentTime = time;
        }
      }
      return scrollY;
    },
    press(x, y) {
      const ring = document.createElement("div");
      ring.style.cssText = `position:fixed;left:${x - 22}px;top:${y - 22}px;width:44px;height:44px;border-radius:50%;border:2px solid #ff2d2d;z-index:2147483646;pointer-events:none`;
      document.documentElement.append(ring);
      const grow = [{ transform: "scale(.25)", opacity: 1 }, { transform: "scale(1)", opacity: 0 }];
      ring.animate(grow, { duration: 420, easing: "ease-out" }).onfinish = () => ring.remove();
    },
    /** Pictures don't show what a browser draws under the hand while something is dragged. */
    carry(card, x, y) {
      const { left, top, width } = card.getBoundingClientRect();
      const copy = card.cloneNode(true) as HTMLElement;
      copy.style.cssText = `position:fixed;left:${left}px;top:${top}px;width:${width}px;margin:0;list-style:none;rotate:2deg;z-index:2147483645;pointer-events:none;box-shadow:0 12px 32px #000a`;
      document.documentElement.append(copy);
      carried = { card: copy, x, y };
    },
    putDown() {
      carried?.card.remove();
      carried = null;
    },
  };
  Object.assign(window, { stage });
}

export class Camera {
  readonly lines: Line[] = [];
  private readonly page: Page;
  private readonly browser: CDPSession;
  private readonly film: ChildProcess;
  private pictures = 0;
  private hand: Point = { x: 880, y: 470 };
  private view = { x: 0, y: 0, zoom: 1 };

  private constructor(page: Page, browser: CDPSession, film: ChildProcess) {
    this.page = page;
    this.browser = browser;
    this.film = film;
  }

  static async on(page: Page, file: string): Promise<Camera> {
    await page.addInitScript(stagehand, FASTER);
    await page.clock.install();
    const browser = await page.context().newCDPSession(page);
    await browser.send("Animation.enable");
    const pictures = ["-f", "image2pipe", "-framerate", String(FPS), "-c:v", "png", "-i", "-"];
    const lossless = ["-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", file];
    const film = spawn("ffmpeg", ["-v", "error", "-y", ...pictures, ...lossless], {
      stdio: ["pipe", "inherit", "inherit"],
    });
    return new Camera(page, browser, film);
  }

  get seconds(): number {
    return this.pictures / FPS;
  }

  /** Words under the picture, until the next ones. They stay long enough to read them. */
  async say(text: string): Promise<void> {
    const last = this.lines.at(-1);
    if (last) {
      const needs = 1.3 + last.text.split(" ").length * 0.27;
      await this.hold(last.from + needs - this.seconds);
      last.to = this.seconds;
    }
    this.lines.push({ text, from: this.seconds, to: Infinity });
    console.log(`${this.seconds.toFixed(1).padStart(5)} s  ${text}`);
  }

  /** Does something that nobody has to see, such as waiting for a page. */
  async off(work: () => Promise<unknown>): Promise<void> {
    await this.page.clock.resume();
    await this.browser.send("Animation.setPlaybackRate", { playbackRate: 1 });
    await work();
    await this.page.evaluate(() => document.fonts.ready);
    await this.page.waitForTimeout(300);
    await this.browser.send("Animation.setPlaybackRate", { playbackRate: 0 });
    await this.page.clock.pauseAt((await this.page.evaluate(() => Date.now())) + 1000);
  }

  async hold(seconds: number): Promise<void> {
    await this.during(seconds, () => {});
  }

  async pointAt(target: Locator | Point): Promise<void> {
    const from = this.hand;
    const to = "x" in target ? (target as Point) : await middleOf(target as Locator);
    const seconds = 0.45 + Math.hypot(to.x - from.x, to.y - from.y) / 1400;
    await this.during(seconds, async (t) => {
      this.hand = { x: between(from.x, to.x, t), y: between(from.y, to.y, t) };
      await this.page.mouse.move(this.hand.x, this.hand.y);
    });
  }

  async press(target: Locator): Promise<void> {
    const box = await target.boundingBox();
    if (box && box.y + box.height > STAGE.height - 24) await this.scrollTo(target, STAGE.height * 0.6);
    await this.pointAt(target);
    await this.hold(0.15);
    await this.page.evaluate(([x, y]) => stage.press(x, y), [this.hand.x, this.hand.y] as const);
    await this.page.mouse.down();
    await this.page.mouse.up();
    await this.hold(0.25);
  }

  async drag(card: Locator, to: Locator): Promise<void> {
    await this.pointAt(card);
    await this.hold(0.2);
    await card.evaluate((element, { x, y }) => stage.carry(element as HTMLElement, x, y), this.hand);
    await this.page.mouse.down();
    await this.pointAt(to);
    await this.hold(0.3);
    await this.page.mouse.up();
    await this.page.evaluate(() => stage.putDown());
    // Until the mouse moves again, the browser doesn't notice what's under it now.
    await this.page.mouse.move(this.hand.x + 1, this.hand.y);
  }

  /** Scrolls the page until something is this far from the top. */
  async scrollTo(target: Locator, top = 90): Promise<void> {
    const [from, to] = await target.evaluate((element, gap) => {
      const most = document.documentElement.scrollHeight - innerHeight;
      return [scrollY, Math.min(Math.max(scrollY + element.getBoundingClientRect().top - gap, 0), most)];
    }, top);
    await this.during(0.6 + Math.abs(to - from) / 1100, (t) =>
      this.page.evaluate((y) => scrollTo({ top: y, behavior: "instant" }), between(from, to, t)),
    );
  }

  /** Goes closer to something, or back to the whole page. */
  async look(target: Locator | null, zoom = 1): Promise<void> {
    const from = this.view;
    const at = target ? await middleOf(target) : { x: 0, y: 0 };
    const [width, height] = [STAGE.width / zoom, STAGE.height / zoom];
    const to = {
      x: clamp(at.x - width / 2, STAGE.width - width),
      y: clamp(at.y - height / 2, STAGE.height - height),
      zoom,
    };
    await this.during(1.1, (t) => {
      const now = between(from.zoom, to.zoom, t);
      // The place that stays put, so that it doesn't swing around while it comes closer.
      const share = from.zoom === to.zoom ? t : (1 / now - 1 / from.zoom) / (1 / to.zoom - 1 / from.zoom);
      this.view = { x: between(from.x, to.x, share), y: between(from.y, to.y, share), zoom: now };
    });
  }

  async wrap(): Promise<void> {
    await this.hold(1);
    const last = this.lines.at(-1);
    if (last) last.to = this.seconds;
    this.film.stdin?.end();
    const [code] = await once(this.film, "close");
    if (code) throw new Error(`ffmpeg stopped with ${code}`);
  }

  private async during(seconds: number, change: (t: number) => unknown): Promise<void> {
    const count = Math.round(seconds * FPS);
    for (let n = 1; n <= count; n++) {
      await change(smooth(n / count));
      await this.take();
    }
  }

  private async take(): Promise<void> {
    const passed = Math.round(++this.pictures * STILL) - Math.round((this.pictures - 1) * STILL);
    await this.page.clock.runFor(passed);
    const { x, y } = this.hand;
    const down = await this.page.evaluate(([ms, left, top]) => stage.step(ms, left, top), [passed, x, y] as const);
    const { data } = await this.browser.send("Page.captureScreenshot", {
      format: "png",
      optimizeForSpeed: true,
      clip: {
        x: this.view.x,
        y: this.view.y + down,
        width: STAGE.width / this.view.zoom,
        height: STAGE.height / this.view.zoom,
        scale: STAGE.scale * this.view.zoom,
      },
    });
    if (!this.film.stdin?.write(Buffer.from(data, "base64"))) await once(this.film.stdin!, "drain");
  }
}

async function middleOf(target: Locator): Promise<Point> {
  const box = await target.boundingBox();
  if (!box) throw new Error(`Nothing to look at: ${target}`);
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}
