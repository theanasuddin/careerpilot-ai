import { ApiError } from "@/lib/api/errors";

/** Pictures of an ad, made ready for the model that copies the words out of them. It sees only so many
 * dots of a picture, so a bigger one goes there in strips, and the small print stays readable. All of
 * this happens in the browser, so little has to be sent. */

/** 280 squares of 48 by 48 dots. The API cuts scans by the same number. */
export const MOST_DOTS = 280 * 48 * 48;
/** A line that's cut in two is whole in the next strip. */
const OVERLAP = 60;
/** As many as the API takes at once, and a little less than it takes in bytes. */
export const MOST_STRIPS = 12;
const MOST_BYTES = 3_800_000;

export type Size = { width: number; height: number };
export type Strip = { top: number; height: number };

/** How wide phones are, in dots. A screenshot of a whole ad is so long that only this gives it away. */
const PHONES = [640, 720, 750, 828, 1080, 1125, 1170, 1179, 1206, 1242, 1260, 1284, 1290, 1320];
/** Letters on a phone's screenshot are three times as big as on a computer's, so it can be smaller. */
const PHONE_WIDTH = 800;

/** Small enough for few strips, and wide enough to read the small print. */
export function goodSize({ width, height }: Size): Size {
  const shape = height / width;
  const onPhone = shape > 2.4 ? PHONES.includes(width) : shape >= 1.7 && width >= 720 && width <= 1440;
  const most = onPhone ? PHONE_WIDTH : shape > 1 ? 1440 : 1920;
  return shrunk({ width, height }, Math.min(1, most / width));
}

function shrunk({ width, height }: Size, by: number): Size {
  return { width: Math.max(1, Math.round(width * by)), height: Math.max(1, Math.round(height * by)) };
}

/** Where to cut a picture. The strips are equally high, so that the last one isn't a sliver. */
export function stripsOf({ width, height }: Size): Strip[] {
  const most = Math.max(Math.floor(MOST_DOTS / width), 2 * OVERLAP);
  if (height <= most) return [{ top: 0, height }];
  const count = Math.ceil((height - OVERLAP) / (most - OVERLAP));
  const step = (height - OVERLAP) / count;
  return Array.from({ length: count }, (_, index) => {
    const top = Math.round(index * step);
    return { top, height: Math.min(height, Math.round((index + 1) * step) + OVERLAP) - top };
  });
}

/** The sizes for all pictures of an ad. A very long one gets smaller, until it fits. */
export function sizesFor(pictures: Size[]): Size[] {
  let sizes = pictures.map(goodSize);
  while (sizes.flatMap(stripsOf).length > MOST_STRIPS) sizes = sizes.map((size) => shrunk(size, 0.95));
  return sizes;
}

const refused = (message: string) => new ApiError(0, "no_picture", message);

/** The strips of all pictures, in their order. Throws an ApiError with a message for people. */
export async function inStrips(files: File[]): Promise<File[]> {
  const pictures = await Promise.all(files.map(opened));
  try {
    const sizes = sizesFor(pictures);
    for (const quality of [0.85, 0.6]) {
      const strips = await Promise.all(
        pictures.flatMap((picture, index) => stripsOf(sizes[index]).map((strip) => cut(picture, sizes[index], strip, quality))),
      );
      if (strips.reduce((sum, { size }) => sum + size, 0) <= MOST_BYTES) {
        return strips.map((strip, index) => new File([strip], `${index + 1}.jpg`, { type: strip.type }));
      }
    }
    throw refused("That's too much for one go. Add fewer pictures, or only the part with the ad.");
  } finally {
    for (const picture of pictures) picture.close();
  }
}

/** How long the longer side of a page is, in dots, and how much of its detail is kept. */
const PAGES = [
  [2200, 0.82],
  [1800, 0.75],
  [1500, 0.65],
  [1200, 0.55],
] as const;

/** Photos of the pages of a document, small enough to go there together and large enough to read.
 * One after the other, because a phone doesn't have the memory for all of them at once. */
export async function asPages(files: File[]): Promise<File[]> {
  for (const [side, quality] of PAGES) {
    const pages: Blob[] = [];
    for (const file of files) {
      const picture = await opened(file);
      const size = shrunk(picture, Math.min(1, side / Math.max(picture.width, picture.height)));
      try {
        pages.push(await cut(picture, size, { top: 0, height: size.height }, quality));
      } finally {
        picture.close();
      }
    }
    if (pages.reduce((sum, { size }) => sum + size, 0) <= MOST_BYTES) {
      return pages.map((page, index) => new File([page], `${index + 1}.jpg`, { type: page.type }));
    }
  }
  throw refused("That's too much for one document. Add fewer photos at a time.");
}

async function opened(file: File): Promise<ImageBitmap> {
  try {
    return await createImageBitmap(file);
  } catch {
    throw refused(`Your browser can't open ${file.name}. Take a screenshot of it and add that.`);
  }
}

async function cut(picture: ImageBitmap, size: Size, { top, height }: Strip, quality: number): Promise<Blob> {
  const canvas = Object.assign(document.createElement("canvas"), { width: size.width, height });
  const paper = canvas.getContext("2d")!;
  // Behind a picture with clear parts.
  paper.fillStyle = "white";
  paper.fillRect(0, 0, size.width, height);
  paper.imageSmoothingQuality = "high";
  const scale = picture.height / size.height;
  paper.drawImage(picture, 0, top * scale, picture.width, height * scale, 0, 0, size.width, height);
  const strip = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", quality));
  if (!strip) throw refused("Your browser couldn't make this picture ready. Copy the ad's text and paste it.");
  return strip;
}
