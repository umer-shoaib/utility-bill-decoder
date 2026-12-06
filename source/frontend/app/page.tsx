"use client";

import { useCallback, useEffect, useState } from "react";
import { GraduationCap, Loader2, RefreshCw, Sparkles, TriangleAlert, Zap } from "lucide-react";
import { BillImage } from "@/components/bill/BillImage";
import { Charges } from "@/components/bill/Charges";
import { Chat } from "@/components/bill/Chat";
import { ExportPanel } from "@/components/bill/ExportPanel";
import { History } from "@/components/bill/History";
import { Overview } from "@/components/bill/Overview";
import { Sidebar } from "@/components/bill/Sidebar";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Verification } from "@/components/bill/Verification";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, pollJob } from "@/lib/api";
import type { Analytics, BillDetail, Evidence, Health, Job, Sample } from "@/types/bill";

const STAGES = ["preprocess", "extract_primary", "extract_secondary", "ocr", "consensus", "tiebreak", "verify", "finalize"];
const STAGE_TEXT: Record<string, string> = {
  queued: "Queued…", preprocess: "Checking image quality…", extract_primary: "Reading the bill (primary AI)…",
  extract_secondary: "Reading the bill (independent second AI)…", ocr: "Running local OCR for cross-checks…",
  consensus: "Comparing readings field by field…", tiebreak: "Asking a third reader about disagreements…",
  verify: "Zooming into disputed regions…", finalize: "Running consistency checks…", done: "Done",
};

export default function Home() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [billId, setBillId] = useState<string | null>(null);
  const [bill, setBill] = useState<BillDetail | null>(null);
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [forecast, setForecast] = useState<string | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<string>("overview");
  const busy = job?.status === "queued" || job?.status === "running";

  useEffect(() => {
    api.health().then(setHealth).catch((e) => setHealthError(e.message));
    api.samples().then(setSamples).catch(() => undefined);
  }, []);

  const loadBill = useCallback(async (id: string) => {
    setError(null);
    const b = await api.bill(id);
    setBill(b);
    setEvidence(null);
    setAnalytics(null);
    setForecast(null);
    if (b.status === "succeeded") {
      api.evidence(id).then(setEvidence).catch(() => undefined);
      api.analytics(id).then(setAnalytics).catch(() => undefined);
      api.forecast(id).then((r) => setForecast(r.answer)).catch(() => undefined);
    }
    return b;
  }, []);

  const runProcess = useCallback(async (id: string, fresh = false) => {
    setError(null);
    try {
      const j = await api.process(id, fresh);
      setJob(j);
      const done = await pollJob(j.id, setJob);
      if (done.status === "failed") {
        setError(done.error || "Processing failed.");
      }
      await loadBill(id);
      api.samples().then(setSamples).catch(() => undefined);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [loadBill]);

  const select = useCallback(async (id: string, autoProcess: boolean) => {
    setBillId(id);
    setTab("overview");
    setJob(null);
    try {
      const b = await loadBill(id);
      if (autoProcess && b.status !== "succeeded") await runProcess(id);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [loadBill, runProcess]);

  const onUpload = async (f: File) => {
    setError(null);
    setBill(null);
    try {
      const r = await api.upload(f);
      await select(r.bill_id, true);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const onSample = async (s: Sample) => {
    setError(null);
    try {
      const r = await api.loadSample(s.dataset, s.bill_id);
      await select(r.bill_id, true);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const stageIdx = job ? Math.max(0, STAGES.indexOf(job.stage)) : 0;
  const ok = bill?.status === "succeeded" && bill.level1;

  return (
    <div className="mx-auto flex w-full max-w-[1600px] flex-col gap-4 p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex size-9 items-center justify-center rounded-xl bg-primary text-primary-foreground"><GraduationCap className="size-5" /></div>
          <div>
            <h1 className="text-lg font-semibold leading-tight">Tariff Tutor</h1>
            <p className="text-xs text-muted-foreground">Understand your K-Electric, LESCO or IESCO bill</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <Button variant={tab === "export" ? "default" : "outline"} size="sm" onClick={() => setTab("export")}><Sparkles /> Generate CSVs</Button>
        </div>
      </header>

      <div className="flex flex-col gap-4 lg:flex-row">
        <Sidebar health={health} healthError={healthError} samples={samples} selected={billId} busy={busy} onUpload={onUpload} onSelectSample={onSample} />

        <main className="min-w-0 flex-1">
          {error && (
            <div role="alert" className="mb-3 flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
              <TriangleAlert className="mt-0.5 size-4 shrink-0" />
              <div className="flex-1">{error}</div>
              {billId && <Button size="xs" variant="outline" onClick={() => runProcess(billId)}>Retry</Button>}
            </div>
          )}

          {tab === "export" ? (
            <div className="flex flex-col gap-3">
              <ExportPanel />
              {billId && <Button variant="ghost" size="sm" className="self-start" onClick={() => setTab("overview")}>← Back to {billId}</Button>}
            </div>
          ) : !billId ? (
            <div className="flex h-[60vh] flex-col items-center justify-center gap-2 rounded-xl border border-dashed bg-background text-center">
              <Zap className="size-8 text-muted-foreground" />
              <p className="font-medium">Upload a bill or pick one from the dataset</p>
              <p className="max-w-md text-sm text-muted-foreground">The app reads the bill with two independent AI models, cross-checks every number against local OCR and arithmetic rules, then lets you ask questions about it.</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
              <div className="h-[50vh] xl:sticky xl:top-4 xl:h-[calc(100vh-6rem)]">
                <BillImage src={api.imageUrl(billId)} alt={`Bill ${billId}`} />
              </div>
              <div className="min-w-0">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="text-sm"><span className="text-muted-foreground">Bill</span> <b>{billId}</b>
                    {bill?.duration_ms ? <span className="text-xs text-muted-foreground"> · processed in {(bill.duration_ms / 1000).toFixed(0)}s</span> : null}</div>
                  <div className="flex gap-2">
                    {!busy && bill?.status !== "succeeded" && <Button size="sm" onClick={() => runProcess(billId)}>Extract details</Button>}
                    {!busy && ok && <Button size="sm" variant="outline" onClick={() => runProcess(billId, true)}><RefreshCw /> Re-extract (fresh)</Button>}
                  </div>
                </div>

                {busy && (
                  <div className="mb-4 rounded-xl border bg-background p-4">
                    <div className="mb-2 flex items-center gap-2 text-sm"><Loader2 className="size-4 animate-spin" /> {STAGE_TEXT[job!.stage] ?? job!.stage}</div>
                    <Progress value={((stageIdx + 1) / STAGES.length) * 100} />
                    <p className="mt-2 text-xs text-muted-foreground">Typically 1–4 minutes: two AI readers plus local OCR run in parallel.</p>
                  </div>
                )}

                {ok ? (
                  <Tabs value={tab} onValueChange={(v) => setTab(String(v))}>
                    <TabsList className="flex-wrap">
                      <TabsTrigger value="overview">Overview</TabsTrigger>
                      <TabsTrigger value="charges">Charges</TabsTrigger>
                      <TabsTrigger value="history">History</TabsTrigger>
                      <TabsTrigger value="verification">Verification</TabsTrigger>
                      <TabsTrigger value="ask">Ask AI</TabsTrigger>
                    </TabsList>
                    <TabsContent value="overview" className="mt-3"><Overview bill={bill!} /></TabsContent>
                    <TabsContent value="charges" className="mt-3"><Charges bill={bill!} /></TabsContent>
                    <TabsContent value="history" className="mt-3"><History data={analytics} forecast={forecast} /></TabsContent>
                    <TabsContent value="verification" className="mt-3"><Verification ev={evidence} /></TabsContent>
                    <TabsContent value="ask" className="mt-3"><Chat billId={billId} /></TabsContent>
                  </Tabs>
                ) : !busy && bill?.status === "failed" ? (
                  <p className="text-sm text-muted-foreground">Extraction failed for this bill. Fix the issue above and press Retry.</p>
                ) : null}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
