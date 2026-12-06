"use client";

import { useRef, useState } from "react";
import { CheckCircle2, FileImage, Loader2, ShieldAlert, Upload } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Health, Sample } from "@/types/bill";

type Props = {
  health: Health | null;
  healthError: string | null;
  samples: Sample[];
  selected: string | null;
  busy: boolean;
  onUpload: (f: File) => void;
  onSelectSample: (s: Sample) => void;
};

export function Sidebar({ health, healthError, samples, selected, busy, onUpload, onSelectSample }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const groups = ["test", "train"].map((ds) => ({ ds, items: samples.filter((s) => s.dataset === ds) }));

  return (
    <aside className="flex w-full flex-col gap-4 lg:w-72 lg:shrink-0">
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Upload a bill</CardTitle>
        </CardHeader>
        <CardContent>
          <button
            type="button"
            aria-label="Upload a bill image"
            disabled={busy}
            onClick={() => input.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDrag(false);
              const f = e.dataTransfer.files?.[0];
              if (f) onUpload(f);
            }}
            className={`flex w-full flex-col items-center gap-2 rounded-lg border-2 border-dashed p-5 text-center text-sm transition ${
              drag ? "border-primary bg-primary/5" : "border-border hover:bg-muted"
            } disabled:opacity-50`}
          >
            {busy ? <Loader2 className="size-6 animate-spin" /> : <Upload className="size-6 text-muted-foreground" />}
            <span className="font-medium">Drop a PNG/JPG here or click</span>
            <span className="text-xs text-muted-foreground">K-Electric, LESCO or IESCO bill · max 15 MB</span>
          </button>
          <input
            ref={input}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUpload(f);
              e.target.value = "";
            }}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Or select a dataset bill</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {groups.map(({ ds, items }) =>
            items.length ? (
              <div key={ds}>
                <div className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">{ds} bills</div>
                <div className="flex flex-col gap-1">
                  {items.map((s) => (
                    <button
                      key={`${s.dataset}-${s.bill_id}`}
                      type="button"
                      disabled={busy}
                      onClick={() => onSelectSample(s)}
                      className={`flex items-center justify-between rounded-md px-2 py-1.5 text-left text-sm transition hover:bg-muted disabled:opacity-50 ${
                        selected === s.bill_id ? "bg-muted font-medium" : ""
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <FileImage className="size-3.5 text-muted-foreground" />
                        {s.bill_id}
                      </span>
                      {s.processed && <CheckCircle2 className="size-3.5 text-emerald-600" aria-label="already processed" />}
                    </button>
                  ))}
                </div>
              </div>
            ) : null,
          )}
          {!samples.length && <p className="text-xs text-muted-foreground">No dataset bills found in source/data.</p>}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">System status</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2 text-xs">
          {healthError && (
            <p className="flex items-start gap-1 text-destructive">
              <ShieldAlert className="mt-0.5 size-3.5 shrink-0" /> {healthError}
            </p>
          )}
          {health && (
            <>
              <div className="flex flex-wrap gap-1">
                <Badge variant={health.keys.openai ? "secondary" : "destructive"}>OpenAI key {health.keys.openai ? "✓" : "missing"}</Badge>
                <Badge variant={health.ocr_available ? "secondary" : "outline"}>Local OCR {health.ocr_available ? "✓" : "off"}</Badge>
              </div>
              <ul className="flex flex-col gap-1.5">
                {health.roles.map((r) => (
                  <li key={r.name} className="rounded-md border bg-muted/30 px-2 py-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-foreground">{r.name}</span>
                      <span className="truncate font-mono text-[10px] text-muted-foreground" title={r.model}>{r.model}</span>
                    </div>
                    <p className="mt-0.5 leading-snug text-muted-foreground">{r.purpose}</p>
                  </li>
                ))}
              </ul>
              {health.warnings.map((w) => (
                <p key={w} className="text-destructive">{w}</p>
              ))}
              <p className="rounded-md bg-amber-50 p-2 text-amber-900 dark:bg-amber-950 dark:text-amber-100">{health.privacy_notice}</p>
            </>
          )}
        </CardContent>
      </Card>
    </aside>
  );
}
