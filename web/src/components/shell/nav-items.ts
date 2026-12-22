import {
  Bot,
  Briefcase,
  ChartColumn,
  FileText,
  Settings,
  SquareKanban,
  Sunrise,
  UserRound,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  /** Extra words the command palette matches on. */
  keywords: string[];
};

export const MAIN_NAV: NavItem[] = [
  { href: "/today", label: "Today", icon: Sunrise, keywords: ["home", "dashboard", "overview"] },
  { href: "/jobs", label: "Jobs", icon: Briefcase, keywords: ["openings", "matches", "search"] },
  {
    href: "/applications",
    label: "Applications",
    icon: SquareKanban,
    keywords: ["tracker", "board", "applied", "saved jobs", "shortlist", "bookmarks"],
  },
  { href: "/documents", label: "Documents", icon: FileText, keywords: ["cv", "resume", "letters"] },
  {
    href: "/profile",
    label: "Profile",
    icon: UserRound,
    keywords: ["experience", "education", "skills", "languages", "about", "name"],
  },
  { href: "/insights", label: "Insights", icon: ChartColumn, keywords: ["stats", "skills", "trends"] },
  { href: "/agent", label: "Agent", icon: Bot, keywords: ["assistant", "chat", "ask", "goal"] },
];

export const SETTINGS_NAV: NavItem = {
  href: "/settings",
  label: "Settings",
  icon: Settings,
  keywords: ["preferences", "account", "theme"],
};

export function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
