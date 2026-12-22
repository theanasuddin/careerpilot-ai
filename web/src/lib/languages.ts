import type { Schemas } from "@/lib/api/client";

export type LanguageCode = Schemas["LanguageOut"]["code"];
export type LanguageLevel = Schemas["LanguageOut"]["level"];

// The type makes sure that every language the API accepts has a name here.
const NAMES: Record<LanguageCode, string> = {
  af: "Afrikaans",
  am: "Amharic",
  ar: "Arabic",
  az: "Azerbaijani",
  be: "Belarusian",
  bg: "Bulgarian",
  bn: "Bengali",
  bs: "Bosnian",
  ca: "Catalan",
  cs: "Czech",
  cy: "Welsh",
  da: "Danish",
  de: "German",
  el: "Greek",
  en: "English",
  es: "Spanish",
  et: "Estonian",
  eu: "Basque",
  fa: "Persian",
  fi: "Finnish",
  fil: "Filipino",
  fr: "French",
  ga: "Irish",
  gl: "Galician",
  gu: "Gujarati",
  ha: "Hausa",
  he: "Hebrew",
  hi: "Hindi",
  hr: "Croatian",
  hu: "Hungarian",
  hy: "Armenian",
  id: "Indonesian",
  ig: "Igbo",
  is: "Icelandic",
  it: "Italian",
  ja: "Japanese",
  ka: "Georgian",
  kk: "Kazakh",
  km: "Khmer",
  kn: "Kannada",
  ko: "Korean",
  ku: "Kurdish",
  ky: "Kyrgyz",
  lb: "Luxembourgish",
  lo: "Lao",
  lt: "Lithuanian",
  lv: "Latvian",
  mk: "Macedonian",
  ml: "Malayalam",
  mn: "Mongolian",
  mr: "Marathi",
  ms: "Malay",
  mt: "Maltese",
  my: "Burmese",
  ne: "Nepali",
  nl: "Dutch",
  no: "Norwegian",
  pa: "Punjabi",
  pl: "Polish",
  ps: "Pashto",
  pt: "Portuguese",
  ro: "Romanian",
  ru: "Russian",
  rw: "Kinyarwanda",
  se: "Northern Sámi",
  si: "Sinhala",
  sk: "Slovak",
  sl: "Slovenian",
  so: "Somali",
  sq: "Albanian",
  sr: "Serbian",
  sv: "Swedish",
  sw: "Swahili",
  ta: "Tamil",
  te: "Telugu",
  th: "Thai",
  ti: "Tigrinya",
  tr: "Turkish",
  uk: "Ukrainian",
  ur: "Urdu",
  uz: "Uzbek",
  vi: "Vietnamese",
  xh: "Xhosa",
  yo: "Yoruba",
  zh: "Chinese",
  zu: "Zulu",
};

export const LANGUAGE_OPTIONS = (Object.entries(NAMES) as [LanguageCode, string][])
  .map(([code, name]) => ({ code, name }))
  .sort((a, b) => a.name.localeCompare(b.name, "en"));

export const LANGUAGE_LEVELS: { value: LanguageLevel; label: string }[] = [
  { value: "a1", label: "A1, beginner" },
  { value: "a2", label: "A2, basic" },
  { value: "b1", label: "B1, everyday" },
  { value: "b2", label: "B2, confident" },
  { value: "c1", label: "C1, fluent" },
  { value: "c2", label: "C2, near native" },
  { value: "native", label: "Native" },
];

export function languageName(code: string): string {
  return NAMES[code as LanguageCode] ?? code.toUpperCase();
}

export function levelLabel(level: LanguageLevel): string {
  return LANGUAGE_LEVELS.find((option) => option.value === level)?.label ?? level;
}

/** "A2" or "native", for the middle of a sentence. */
export function shortLevel(level: LanguageLevel): string {
  return level === "native" ? "native" : level.toUpperCase();
}
