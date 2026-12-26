import {
  Award,
  BriefcaseBusiness,
  File,
  GraduationCap,
  Languages,
  MessageSquareQuote,
  ScrollText,
  Shapes,
  type LucideIcon,
} from "lucide-react";

import type { AttachmentKind } from "@/lib/api/client";

const ICONS: Record<AttachmentKind, LucideIcon> = {
  work_certificate: BriefcaseBusiness,
  diploma: GraduationCap,
  transcript: ScrollText,
  certificate: Award,
  language: Languages,
  reference: MessageSquareQuote,
  work_sample: Shapes,
  other: File,
};

export function KindIcon({ kind, className }: { kind: AttachmentKind; className?: string }) {
  const Icon = ICONS[kind];
  return <Icon className={className} aria-hidden="true" />;
}
