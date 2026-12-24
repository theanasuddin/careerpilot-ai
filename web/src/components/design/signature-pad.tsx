"use client";

import { useRef, useState, type PointerEvent } from "react";

import { pathOf, pressureOf, SHEET, shapeOf, type PenPoint, type Shape } from "@/lib/ink";

/** A white sheet to sign on, with a pen, a finger or the mouse. */
export function SignaturePad({ ink, onStroke }: { ink: Shape[]; onStroke: (shape: Shape) => void }) {
  // What the pen is drawing right now.
  const [stroke, setStroke] = useState<PenPoint[]>([]);
  const pen = useRef<{ id: number; time: number; points: PenPoint[] } | null>(null);

  function begin(event: PointerEvent<SVGSVGElement>) {
    // A second finger, or the heel of the hand, doesn't draw.
    if (pen.current || event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    pen.current = { id: event.pointerId, time: event.timeStamp, points: [] };
    follow(event);
  }

  function follow(event: PointerEvent<SVGSVGElement>) {
    const drawing = pen.current;
    if (drawing?.id !== event.pointerId) return;
    const sheet = event.currentTarget.getBoundingClientRect();
    // The pen is seen more often than the screen shows a new picture.
    const seen = event.nativeEvent.getCoalescedEvents?.() ?? [];
    for (const at of seen.length ? seen : [event.nativeEvent]) {
      const x = within(((at.clientX - sheet.left) / sheet.width) * SHEET.width, SHEET.width);
      const y = within(((at.clientY - sheet.top) / sheet.height) * SHEET.height, SHEET.height);
      const last = drawing.points.at(-1);
      const way = last ? Math.hypot(x - last[0], y - last[1]) : 1;
      if (way < 1) continue;
      const passed = Math.max(1, at.timeStamp - drawing.time);
      const measured = at.pointerType === "pen" && at.pressure > 0;
      const pressure = measured ? at.pressure : last ? pressureOf(way / passed, last[2], passed) : 0.5;
      drawing.points.push([x, y, pressure]);
      drawing.time = at.timeStamp;
    }
    setStroke([...drawing.points]);
  }

  function end(event: PointerEvent<SVGSVGElement>) {
    if (pen.current?.id !== event.pointerId) return;
    onStroke(shapeOf(pen.current.points));
    pen.current = null;
    setStroke([]);
  }

  return (
    <svg
      viewBox={`0 0 ${SHEET.width} ${SHEET.height}`}
      role="img"
      aria-label="A sheet of paper to sign on"
      onPointerDown={begin}
      onPointerMove={follow}
      onPointerUp={end}
      onPointerCancel={end}
      className="block w-full cursor-crosshair touch-none select-none rounded-lg bg-white text-black ring-1 ring-line"
    >
      <path d={`M40 ${SHEET.height * 0.74}H${SHEET.width - 40}`} stroke="#c8c8c8" strokeDasharray="1 5" strokeLinecap="round" strokeWidth={1.5} />
      <path d={pathOf(stroke.length ? [...ink, shapeOf(stroke)] : ink)} fill="currentColor" />
    </svg>
  );
}

function within(at: number, most: number): number {
  return Math.min(most, Math.max(0, at));
}
