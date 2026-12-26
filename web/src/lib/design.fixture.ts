import type { CvPiece, Design, DesignPage, DesignPreview } from "@/lib/api/client";
import { PART_NAMES } from "@/lib/design";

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
  called: {},
  file_names: "company",
};
const SHORELINE: Design = {
  ...CLASSIC,
  style: "shoreline",
  typeface: "inter",
  colour: "red",
  name: "left",
  headings: "written",
  justified: false,
};

/** A section of their own, unless it says something else. */
export const PIECE: CvPiece = {
  key: "",
  part: "own",
  name: "",
  about: "",
  start_date: null,
  end_date: null,
  is_current: false,
  on_cv: true,
};

/** What the API says to someone who hasn't chosen anything, with two of the styles. */
export const DESIGN_PAGE: DesignPage = {
  choices: { style: "classic" },
  styles: { classic: CLASSIC, shoreline: SHORELINE },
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
  summary: false,
  pieces: [
    { ...PIECE, key: "engineer", part: "experience", name: "Data Engineer", about: "Kuura Oy", start_date: "2022-01", is_current: true },
    { ...PIECE, key: "intern", part: "experience", name: "Intern", about: "Halla Labs", start_date: "2021" },
    { ...PIECE, key: "msc", part: "education", name: "MSc in Computer Science", about: "Tampere University" },
  ],
  headings: {
    en: { ...PART_NAMES },
    fi: { ...PART_NAMES, summary: "Profiili", skills: "Taidot", experience: "Työkokemus", education: "Koulutus" },
  },
  uploaded_headings: {},
  skills: 12,
  language: "en",
  signature: null,
  file_names: {
    short: "Mira-Lind-CV.pdf",
    company: "Mira-Lind-CV-Kaarnavene-Labs.pdf",
    job: "Mira-Lind-CV-Backend-Developer-Python-Kaarnavene-Labs.pdf",
  },
};

export const PREVIEW: DesignPreview = {
  pages: ["AAAA"],
  size: 10.5,
  tighter: false,
  fits: true,
  crowded: false,
  advice: null,
  nearly_empty: false,
  left_out: [],
  odd_headings: [],
  title: "Mira Lind, CV",
  application: null,
  example: false,
};
