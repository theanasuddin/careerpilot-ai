"use client";

import { CircleAlert, RotateCw } from "lucide-react";

import { ApiError } from "@/lib/api/errors";

import { Button } from "./button";
import { Card } from "./card";

export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const message =
    error instanceof ApiError ? error.message : "Something went wrong while loading this page.";
  return (
    <Card className="flex flex-col items-start gap-4" role="alert">
      <div className="flex items-start gap-3">
        <CircleAlert className="mt-0.5 size-5 shrink-0 text-accent-text" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-medium text-fg">This page didn&apos;t load</p>
          <p className="text-sm text-fg-muted">{message}</p>
        </div>
      </div>
      <Button variant="secondary" size="sm" onClick={onRetry}>
        <RotateCw aria-hidden="true" />
        Try again
      </Button>
    </Card>
  );
}
