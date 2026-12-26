import type { AttachmentDetail, Pack, PackPart, PaperFact, Spot } from "@/lib/api/client";

/** Made-up documents for the tests, and what goes out with an application. */

export function anAttachment(more: Partial<AttachmentDetail> = {}): AttachmentDetail {
  return {
    id: "p1",
    kind: "work_certificate",
    title: "Software Developer",
    issuer: "Tuulikello Oy",
    issued_on: "2026-06",
    language: "en",
    label: "Work certificate, Tuulikello",
    name: "Aino-Lumme-Work-Certificate-Tuulikello.pdf",
    file_name: "scan_0021.pdf",
    size_bytes: 62_000,
    pages: 1,
    is_scan: false,
    signed: false,
    shows: [],
    covered: false,
    checked: false,
    offers: 0,
    created_at: "2026-12-20T08:00:00Z",
    link: null,
    looks_like: null,
    is_read: true,
    read_by: null,
    found: [],
    bars: [],
    facts: [],
    ...more,
  };
}

export function aFact(key: string, more: Partial<PaperFact> = {}): PaperFact {
  return { key, kind: "dates", says: `It says ${key}.`, now: null, yes: "Use these dates", line: null, ...more };
}

/** Where an identity code stands on the first page. */
export const CODE: Spot = { page: 0, left: 0.2, top: 0.1, right: 0.4, bottom: 0.12, kind: "identity_code" };

export function aPart(key: string, more: Partial<PackPart> = {}): PackPart {
  const isPaper = key !== "letter" && key !== "cv";
  return {
    key,
    label: isPaper ? `Certificate ${key}` : key === "cv" ? "CV" : "Cover letter",
    name: `Aino-Lumme-${key}.pdf`,
    chosen: !isPaper,
    suggested: !isPaper,
    why: isPaper ? "The ad doesn't ask for it." : "The ad asks for it.",
    ready: true,
    pages: isPaper ? 1 : null,
    size_bytes: isPaper ? 62_000 : null,
    shows: [],
    ...more,
  };
}

export function aPack(more: Partial<Pack> = {}): Pack {
  return {
    asked: [],
    no_letter: null,
    one_file: null,
    written: null,
    written_line: null,
    parts: [aPart("letter"), aPart("cv")],
    missing: [],
    notes: [],
    is_theirs: false,
    name: "Aino-Lumme-Application-Tulva",
    ...more,
  };
}
