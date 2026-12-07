"use client";

import { useCallback, useEffect, useState } from "react";
import { BarChart3, FileSearch, GraduationCap, LayoutDashboard, Loader2, MessagesSquare, Receipt, RefreshCw, ScanText, ShieldCheck, Sparkles, TriangleAlert, Zap } from "lucide-react";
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
      <header className="glass relative z-20 sm:sticky sm:top-3 flex flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-2.5">
        <div className="flex items-center gap-3">
          <div className="bg-brand flex size-10 items-center justify-center rounded-xl text-white shadow-lg shadow-primary/30">
            <GraduationCap className="size-5" aria-hidden />
          </div>
          <div>
            <h1 className="text-brand text-xl font-bold leading-tight">Tariff Tutor</h1>
            <p className="text-xs text-muted-foreground">Understand your K-Electric, LESCO or IESCO bill</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <Button size="sm" onClick={() => setTab("export")}
            className={tab === "export" ? "bg-brand text-white shadow-md shadow-primary/30" : "bg-brand text-white opacity-90 shadow-md shadow-primary/20 transition-opacity duration-200 hover:opacity-100"}>
            <Sparkles /> Generate CSVs
          </Button>
        </div>
      </header>

      <div className="flex flex-col gap-4 lg:flex-row">
        <Sidebar health={health} healthError={healthError} samples={samples} selected={billId} busy={busy} onUpload={onUpload} onSelectSample={onSample} />

        <main className="min-w-0 flex-1">
          {error && (
            <div role="alert" className="mb-3 flex items-start gap-2 rounded-2xl border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive backdrop-blur">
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
            <section className="glass flex min-h-[60vh] flex-col items-center justify-center gap-5 rounded-3xl px-6 py-10 text-center">
              <div className="bg-brand flex size-16 items-center justify-center rounded-2xl text-white shadow-xl shadow-primary/30">
                <Zap className="size-8" aria-hidden />
              </div>
              <div className="flex flex-col gap-2">
                <h2 className="text-3xl font-bold tracking-tight md:text-4xl">
                  Your electricity bill, <span className="text-brand">explained</span>
                </h2>
                <p className="mx-auto max-w-xl text-muted-foreground">
                  Upload a bill or pick one from the list. Two independent AI readers extract every number, local OCR and
                  arithmetic rules cross-check them, and you can ask questions in plain English.
                </p>
              </div>
              <ul className="grid w-full max-w-2xl grid-cols-1 gap-3 text-left sm:grid-cols-3">
                {[
                  { icon: FileSearch, title: "Two AI readers", text: "Every field read twice, independently", tone: "from-violet-500 to-indigo-500" },
                  { icon: ShieldCheck, title: "Cross-checked", text: "OCR + arithmetic rules, never guessed", tone: "from-emerald-500 to-teal-500" },
                  { icon: MessagesSquare, title: "Ask anything", text: "Answers grounded in your bill", tone: "from-amber-500 to-orange-500" },
                ].map((f) => (
                  <li key={f.title} className="rounded-2xl border border-border/60 bg-background/50 p-4">
                    <div className={`mb-2 flex size-9 items-center justify-center rounded-xl bg-gradient-to-br ${f.tone} text-white`}>
                      <f.icon className="size-4.5" aria-hidden />
                    </div>
                    <div className="font-heading font-semibold">{f.title}</div>
                    <div className="text-sm text-muted-foreground">{f.text}</div>
                  </li>
                ))}
              </ul>
            </section>
          ) : (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
              <div className="h-[50vh] xl:sticky xl:top-24 xl:h-[calc(100vh-7.5rem)]">
                <BillImage src={api.imageUrl(billId)} alt={`Bill ${billId}`} />
              </div>
              <div className="min-w-0">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-baseline gap-2">
                    <h2 className="text-2xl font-bold tracking-tight">{billId}</h2>
                    {bill?.duration_ms ? <span className="text-xs text-muted-foreground">processed in {(bill.duration_ms / 1000).toFixed(0)}s</span> : null}
                  </div>
                  <div className="flex gap-2">
                    {!busy && bill?.status !== "succeeded" && <Button size="sm" onClick={() => runProcess(billId)}>Extract details</Button>}
                    {!busy && ok && <Button size="sm" variant="outline" onClick={() => runProcess(billId, true)}><RefreshCw /> Re-extract (fresh)</Button>}
                  </div>
                </div>

                {busy && (
                  <div className="glass mb-4 rounded-2xl p-4" role="status" aria-live="polite">
                    <div className="mb-2 flex items-center gap-2 text-sm"><Loader2 className="size-4 animate-spin" /> {STAGE_TEXT[job!.stage] ?? job!.stage}</div>
                    <Progress value={((stageIdx + 1) / STAGES.length) * 100} />
                    <p className="mt-2 text-xs text-muted-foreground">Typically 1–4 minutes: two AI readers plus local OCR run in parallel.</p>
                  </div>
                )}

                {ok ? (
                  <Tabs value={tab} onValueChange={(v) => setTab(String(v))}>
                    <TabsList className="glass h-auto! w-full flex-wrap gap-1 rounded-2xl p-1.5 sm:w-fit">
                      {[
                        { v: "overview", label: "Overview", icon: LayoutDashboard },
                        { v: "charges", label: "Charges", icon: Receipt },
                        { v: "history", label: "History", icon: BarChart3 },
                        { v: "verification", label: "Verification", icon: ScanText },
                        { v: "ask", label: "Ask AI", icon: MessagesSquare },
                      ].map((t) => (
                        <TabsTrigger key={t.v} value={t.v}
                          className="min-h-9 rounded-xl px-3 duration-200 data-active:bg-brand! data-active:text-white! data-active:shadow-md data-active:shadow-primary/30 dark:data-active:border-transparent">
                          <t.icon aria-hidden /> {t.label}
                        </TabsTrigger>
                      ))}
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
