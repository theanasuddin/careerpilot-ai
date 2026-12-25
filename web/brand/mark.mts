/** The logo for pictures. The app draws the same one in components/brand/logo-mark.tsx. */
export const RED = "#ff2d2d";

const SWELL = "M2.5 24.5 C10 24.5 10.5 15 16 15 C21.5 15 22 24.5 29.5 24.5";

/** Land that rises out of the sea, and somebody who lands on it. Small ones need a stronger line. */
export const mark = ({ line = "#fff", width = 2.8, dot = 3.6 } = {}) =>
  `<svg viewBox="0 0 32 32"><path d="${SWELL}" fill="none" stroke="${line}" stroke-width="${width}" stroke-linecap="round"/>
  <circle cx="16" cy="8" r="${dot}" fill="${RED}"/></svg>`;
