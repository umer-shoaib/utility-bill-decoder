"use client";

import { useRef, useState } from "react";
import { Activity, CheckCircle2, CloudUpload, Files, Loader2, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Health, Sample } from "@/types/bill";

const DOT: Record<string, string> = { KESC: "bg-sky-500", LESCO: "bg-emerald-500", IESCO: "bg-violet-500" };

function SectionTitle({ icon: Icon, children, tone }: { icon: React.ElementType; children: React.ReactNode; tone: string }) {
  return (
    <CardTitle className="flex items-center gap-2 text-sm font-semibold">
      <span className={`flex size-6 items-center justify-center rounded-lg bg-gradient-to-br text-white ${tone}`}><Icon className="size-3.5" aria-hidden /></span>
      {children}
    </CardTitle>
  );
}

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
          <SectionTitle icon={CloudUpload} tone="from-violet-500 to-indigo-600">Upload a bill</SectionTitle>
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
            className={`group flex w-full flex-col items-center gap-2 rounded-2xl border-2 border-dashed p-5 text-center text-sm transition-colors duration-200 ${
              drag ? "border-primary bg-primary/10" : "border-primary/30 bg-primary/5 hover:border-primary/60 hover:bg-primary/10"
            } disabled:opacity-50`}
          >
            <span className="bg-brand flex size-11 items-center justify-center rounded-full text-white shadow-lg shadow-primary/30 transition-transform duration-200 group-hover:scale-105">
              {busy ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <CloudUpload className="size-5" aria-hidden />}
            </span>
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
          <SectionTitle icon={Files} tone="from-sky-500 to-cyan-600">Or pick a dataset bill</SectionTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {groups.map(({ ds, items }) =>
            items.length ? (
              <div key={ds}>
                <div className="mb-1 px-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">{ds} bills</div>
                <div className="flex flex-col gap-1">
                  {items.map((s) => (
                    <button
                      key={`${s.dataset}-${s.bill_id}`}
                      type="button"
                      disabled={busy}
                      onClick={() => onSelectSample(s)}
                      aria-current={selected === s.bill_id ? "true" : undefined}
                      className={`flex min-h-9 items-center justify-between rounded-xl px-2.5 py-1.5 text-left text-sm transition-colors duration-200 disabled:opacity-50 ${
                        selected === s.bill_id ? "bg-brand font-medium text-white shadow-md shadow-primary/25" : "hover:bg-primary/10"
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <span className={`size-2 rounded-full ring-2 ring-white/70 ${DOT[s.bill_id.split("_")[0]] ?? "bg-muted-foreground"}`} aria-hidden />
                        {s.bill_id}
                      </span>
                      {s.processed && <CheckCircle2 className={`size-4 ${selected === s.bill_id ? "text-white" : "text-emerald-600 dark:text-emerald-400"}`} aria-label="already processed" />}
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
          <SectionTitle icon={Activity} tone="from-emerald-500 to-teal-600">System status</SectionTitle>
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
                <Badge className={health.keys.openai ? "border-0 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300" : ""} variant={health.keys.openai ? "secondary" : "destructive"}>
                  <span className={`size-1.5 rounded-full ${health.keys.openai ? "bg-emerald-500" : "bg-white"}`} aria-hidden /> OpenAI key {health.keys.openai ? "ready" : "missing"}
                </Badge>
                <Badge className={health.ocr_available ? "border-0 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300" : ""} variant={health.ocr_available ? "secondary" : "outline"}>
                  <span className={`size-1.5 rounded-full ${health.ocr_available ? "bg-emerald-500" : "bg-muted-foreground"}`} aria-hidden /> Local OCR {health.ocr_available ? "ready" : "off"}
                </Badge>
              </div>
              <ul className="flex flex-col gap-1.5">
                {health.roles.map((r) => (
                  <li key={r.name} className="rounded-xl border border-border/60 bg-background/40 px-2.5 py-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-foreground">{r.name}</span>
                      <span className="truncate rounded-md bg-primary/10 px-1.5 py-0.5 font-mono text-[10px] text-primary" title={r.model}>{r.model}</span>
                    </div>
                    <p className="mt-0.5 leading-snug text-muted-foreground">{r.purpose}</p>
                  </li>
                ))}
              </ul>
              {health.warnings.map((w) => (
                <p key={w} className="text-destructive">{w}</p>
              ))}
              <p className="rounded-xl border border-amber-300/60 bg-amber-50/80 p-2 text-amber-900 dark:border-amber-500/30 dark:bg-amber-950/50 dark:text-amber-100">{health.privacy_notice}</p>
            </>
          )}
        </CardContent>
      </Card>
    </aside>
  );
}
