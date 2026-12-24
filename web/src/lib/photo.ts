import { boundsOf, type Bounds, type Shape } from "@/lib/ink";
import { onSheet, trace, type Picture } from "@/lib/trace";

/** The signature on a photo or a scan, in the middle of the sheet. All of it happens in the
 * browser. Null when there's none to be found, and an error when it's no picture. */
export async function signatureOn(file: Blob): Promise<Shape[] | null> {
  const photo = await createImageBitmap(file);
  try {
    const whole = { left: 0, top: 0, right: photo.width, bottom: photo.height };
    const found = look(photo, whole, 1200);
    // On a photo of a whole page a signature is small, so the second look is from close up.
    return found && onSheet(look(photo, around(boundsOf(found), whole), 1600) ?? found);
  } finally {
    photo.close();
  }
}

/** What's in a part of the photo, where it is on all of it. */
function look(photo: ImageBitmap, part: Bounds, most: number): Shape[] | null {
  const [width, height] = [part.right - part.left, part.bottom - part.top];
  const scale = Math.min(1, most / Math.max(width, height));
  const found = trace(dotsOf(photo, part, Math.ceil(width * scale), Math.ceil(height * scale)));
  return found?.map((shape) => shape.map(([x, y]) => [part.left + x / scale, part.top + y / scale])) ?? null;
}

function around({ left, top, right, bottom }: Bounds, whole: Bounds): Bounds {
  const [beside, above] = [(right - left) * 0.1, (bottom - top) * 0.1];
  return {
    left: Math.max(whole.left, Math.floor(left - beside)),
    top: Math.max(whole.top, Math.floor(top - above)),
    right: Math.min(whole.right, Math.ceil(right + beside)),
    bottom: Math.min(whole.bottom, Math.ceil(bottom + above)),
  };
}

function dotsOf(photo: ImageBitmap, { left, top, right, bottom }: Bounds, width: number, height: number): Picture {
  const canvas = Object.assign(document.createElement("canvas"), { width, height });
  const paper = canvas.getContext("2d", { willReadFrequently: true })!;
  // Behind a picture that's clear around the ink.
  paper.fillStyle = "white";
  paper.fillRect(0, 0, width, height);
  paper.imageSmoothingQuality = "high";
  paper.drawImage(photo, left, top, right - left, bottom - top, 0, 0, width, height);
  return paper.getImageData(0, 0, width, height);
}
