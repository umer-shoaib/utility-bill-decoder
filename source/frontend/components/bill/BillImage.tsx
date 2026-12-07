"use client";

import { useState } from "react";
import { Maximize2, Minus, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";

export function BillImage({ src, alt }: { src: string; alt: string }) {
  const [zoom, setZoom] = useState(1);
  const [failed, setFailed] = useState(false);
  return (
    <div className="glass flex h-full flex-col overflow-hidden rounded-2xl">
      <div className="flex items-center justify-between border-b border-border/60 px-3 py-1.5 text-xs text-muted-foreground">
        <span>Original image (unchanged)</span>
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="icon-xs" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}>
            <Minus />
          </Button>
          <span className="w-10 text-center tabular-nums">{Math.round(zoom * 100)}%</span>
          <Button variant="ghost" size="icon-xs" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(4, z + 0.25))}>
            <Plus />
          </Button>
          <a href={src} target="_blank" rel="noreferrer" aria-label="Open full size" className="rounded p-1 hover:bg-muted">
            <Maximize2 className="size-3.5" />
          </a>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto bg-muted/30 p-2">
        {failed ? (
          <p className="p-6 text-center text-sm text-destructive">The image could not be loaded from the backend.</p>
        ) : (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={src}
            alt={alt}
            onError={() => setFailed(true)}
            style={{ width: `${zoom * 100}%`, maxWidth: "none" }}
            className="mx-auto block rounded-lg shadow-md"
          />
        )}
      </div>
    </div>
  );
}
