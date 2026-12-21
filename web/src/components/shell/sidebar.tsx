"use client";

import { Logo } from "@/components/brand/logo";
import { ThemeMenu } from "@/components/theme/theme-menu";

import { SETTINGS_NAV } from "./nav-items";
import { NavLink, NavList } from "./nav-list";
import { SearchButton } from "./search-button";
import { UserMenu } from "./user-menu";

export function Sidebar() {
  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col gap-6 border-r border-line bg-fill px-4 py-6 lg:flex">
      <Logo href="/today" className="px-2" />
      <SearchButton />
      <NavList />
      <div className="mt-auto space-y-3">
        <NavLink item={SETTINGS_NAV} />
        <div className="px-1">
          <ThemeMenu />
        </div>
        <div className="border-t border-line pt-3">
          <UserMenu />
        </div>
      </div>
    </aside>
  );
}
