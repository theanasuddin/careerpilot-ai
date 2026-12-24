import type { Design, DesignPage, DesignPreview } from "@/lib/api/client";

const CLASSIC: Design = {
  style: "classic",
  typeface: "latin_modern",
  colour: "black",
  size: 0,
  spacing: "normal",
  margins: "normal",
  name: "centre",
  headings: "small_caps",
  lines: true,
  justified: true,
  skills_by_kind: true,
  most_skills: null,
  pages: null,
  paper: "a4",
  signature: false,
  order: null,
  language: null,
};
const PILOT: Design = {
  ...CLASSIC,
  style: "pilot",
  typeface: "inter",
  colour: "red",
  name: "left",
  headings: "written",
  justified: false,
};

/** What the API says to someone who hasn't chosen anything, with two of the styles. */
export const DESIGN_PAGE: DesignPage = {
  choices: { style: "classic" },
  styles: { classic: CLASSIC, pilot: PILOT },
  typefaces: {
    latin_modern: { size: 10.5, small_caps: true },
    charter: { size: 10, small_caps: true },
    inter: { size: 9.5, small_caps: false },
  },
  colours: { black: "000000", red: "D41F1F" },
  usual_order: [
    "skills", "experience", "project", "education", "certificate", "publication", "volunteering", "languages", "own",
  ],
  parts: ["skills", "experience", "education", "languages"],
  skills: 12,
  language: "en",
  signature: null,
};

export const PREVIEW: DesignPreview = {
  pages: ["AAAA"],
  size: 10.5,
  tighter: false,
  fits: true,
  advice: null,
  nearly_empty: false,
  left_out: [],
  title: "Mira Lind, CV",
  application: null,
  example: false,
};
