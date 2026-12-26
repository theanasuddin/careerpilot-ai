import { Fragment } from "react";

/** "300 ms", "5 %", "€ 500". What belongs to a number shouldn't stand at the start of the next
 * line. */
const WITH_ITS_UNIT =
  /((?:[$€£]\s)?\b\d[\d.,]*\s(?:%|€|[kMGT]?B|[kM]?W|[kMG]Hz|ms|s|min|h|km|m|cm|mm|kg|g|pm|am)(?![\p{L}\d])|[$€£]\s\d[\d.,]*)/u;

/** Text whose numbers stay on one line with their units. The characters are the same, so that a
 * copy of it is, too. */
export function Unbroken({ text }: { text: string }) {
  const parts = text.split(WITH_ITS_UNIT);
  if (parts.length === 1) return text;
  return parts.map((part, index) =>
    index % 2 ? (
      <span key={index} className="whitespace-nowrap">
        {part}
      </span>
    ) : (
      <Fragment key={index}>{part}</Fragment>
    ),
  );
}
