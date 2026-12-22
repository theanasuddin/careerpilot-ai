import type { ReactNode } from "react";

import type { CvChange } from "@/lib/api/client";

/** What's new has a shade behind it. Red and green would look like right and wrong. */
export const NEW_CLASSES = "rounded-sm bg-fg/10 box-decoration-clone px-0.5 text-fg no-underline";

function PartOf({ kind, text }: CvChange["diff"][number]): ReactNode {
  if (kind === "same") return text;
  return kind === "gone" ? <del className="text-fg-muted">{text}</del> : <ins className={NEW_CLASSES}>{text}</ins>;
}

/** Before and after in one text: what goes is struck out, and what comes is marked. */
export function DiffText({ change: { diff, before, after } }: { change: CvChange }) {
  // Two texts with little in common are easier to read one after the other.
  const apart = !diff.some(({ kind }) => kind === "same");
  return (
    <>
      <span className="sr-only">
        {before.length ? `On your profile: ${before[0]} ` : ""}
        {after.length ? `Suggested: ${after[0]}` : "Suggested: leave it out."}
      </span>
      <span aria-hidden="true">
        {diff.map((part, index) =>
          apart ? (
            <span key={index} className={index ? "mt-2 block" : "block"}>
              <PartOf {...part} />
            </span>
          ) : (
            <span key={index}>
              {index ? " " : null}
              <PartOf {...part} />
            </span>
          ),
        )}
      </span>
    </>
  );
}
