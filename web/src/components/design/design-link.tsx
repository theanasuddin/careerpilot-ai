"use client";

import { Palette } from "lucide-react";

import { ButtonLink } from "@/components/ui/button";
import { designHref, type Shown } from "@/lib/design";

/** To where people choose what their documents look like, with this one to try it on. */
export function DesignLink({ applicationId, show }: { applicationId: string; show: Shown }) {
  return (
    <ButtonLink href={designHref(applicationId, show)} size="sm" variant="ghost">
      <Palette aria-hidden="true" />
      Change the design
    </ButtonLink>
  );
}
