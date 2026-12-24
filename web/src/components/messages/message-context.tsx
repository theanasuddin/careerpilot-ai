"use client";

import { createContext, useContext, useMemo, type ReactNode } from "react";

import { useOpenState } from "@/components/ui/use-open-state";

type MessageContextValue = {
  open: boolean;
  setOpen: (open: boolean) => void;
};

const MessageContext = createContext<MessageContextValue | null>(null);

/** Menus, the palette and pages that broke all open the same dialog. */
export function MessageProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useOpenState();
  const value = useMemo(() => ({ open, setOpen }), [open, setOpen]);
  return <MessageContext value={value}>{children}</MessageContext>;
}

export function useMessageDialog(): MessageContextValue {
  const value = useContext(MessageContext);
  if (!value) throw new Error("useMessageDialog must be used inside MessageProvider");
  return value;
}
