/**
 * Draws the icons and the pictures that carry the name, each in its place:
 *
 *   pnpm brand
 *
 * Inter has to be installed. It takes a few seconds.
 */
import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { chromium } from "@playwright/test";

import { mark } from "./mark.mts";
import { PICTURES } from "./pictures.mts";

const root = join(import.meta.dirname, "../..");
const chrome = process.env.CHROME_PATH;
const browser = await chromium.launch(chrome ? { executablePath: chrome } : { channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });

/** `share` is how much of the tile the mark takes, and `corner` how round it is. */
async function tile(size: number, share = 0.7, corner = 0): Promise<Buffer> {
  const small = size <= 48;
  await page.setContent(`<style>body { margin: 0; background: #0000 } div { display: grid; place-items: center;
    width: ${size}px; height: ${size}px; border-radius: ${size * corner}px; background: #0f0f0f }
    svg { width: ${size * share}px; height: ${size * share}px }</style>
    <div>${mark(small ? { width: 3.6, dot: 4.4 } : {})}</div>`);
  return page.locator("div").screenshot({ omitBackground: true });
}

/** An icon in the old format that some browsers still ask for. It may have PNGs in it. */
function ico(pictures: { size: number; png: Buffer }[]): Buffer {
  const head = Buffer.alloc(6 + 16 * pictures.length);
  head.writeUInt16LE(1, 2);
  head.writeUInt16LE(pictures.length, 4);
  let at = head.length;
  pictures.forEach(({ size, png }, index) => {
    const entry = 6 + 16 * index;
    head.writeUInt8(size, entry);
    head.writeUInt8(size, entry + 1);
    head.writeUInt16LE(1, entry + 4);
    head.writeUInt16LE(32, entry + 6);
    head.writeUInt32LE(png.length, entry + 8);
    head.writeUInt32LE(at, entry + 12);
    at += png.length;
  });
  return Buffer.concat([head, ...pictures.map(({ png }) => png)]);
}

const save = (path: string, data: Buffer) => writeFileSync(join(root, path), data);

// Phones cut the first one to their own shape, and the last one to any.
save("web/src/app/apple-icon.png", await tile(180, 0.66));
save("web/public/icons/192.png", await tile(192, 0.72, 0.22));
save("web/public/icons/512.png", await tile(512, 0.72, 0.22));
save("web/public/icons/maskable.png", await tile(512, 0.56));
save("web/public/email/logo.png", await tile(120, 0.72, 0.26));
const small = [16, 32, 48];
const pngs = [];
for (const size of small) pngs.push({ size, png: await tile(size, 0.86, 0.22) });
save("web/src/app/favicon.ico", ico(pngs));

for (const [path, html] of Object.entries(PICTURES)) {
  await page.setContent(html);
  save(path, await page.locator(".picture").screenshot());
}
await browser.close();
