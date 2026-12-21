// Shared look for dropdown menus, matching the portfolio's theme menu.
export const menuContentClasses =
  "z-50 min-w-44 overflow-hidden rounded-lg bg-fill p-1 shadow-lg ring-1 ring-line animate-pop";

// Highlighted items get the portfolio's red hover fill. The fill uses the darker red so
// white text stays above 4.5:1.
export const menuItemClasses =
  "flex w-full cursor-pointer select-none items-center gap-2 rounded-md px-3 py-1.5 text-sm text-fg outline-none transition-colors data-[highlighted]:bg-accent-fill data-[highlighted]:text-white data-[disabled]:pointer-events-none data-[disabled]:opacity-50";
