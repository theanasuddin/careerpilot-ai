"use client";

import { Eye } from "lucide-react";

import { ButtonLink } from "@/components/ui/button";
import { countOf } from "@/lib/agent";
import { useNotices } from "@/lib/api/noticed";

/** From a CV to what people would miss in it, with how much there is. */
export function NoticedLink() {
  const { data } = useNotices();
  const open = data?.notices.filter((notice) => !notice.left).length;
  return (
    <ButtonLink href="/profile#noticed" size="sm" variant="ghost">
      <Eye aria-hidden="true" />
      What people notice
      {open ? (
        <>
          <span className="sr-only">, {countOf(open, "thing")}</span>
          <span aria-hidden="true" className="rounded-md bg-line/50 px-1.5 text-xs leading-5 text-fg">
            {open}
          </span>
        </>
      ) : null}
    </ButtonLink>
  );
}
