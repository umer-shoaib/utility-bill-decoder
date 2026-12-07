"use client";

import { useEffect, useState } from "react";
import { Download, Loader2, Play, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, pollJob } from "@/lib/api";
import type { Job } from "@/types/bill";

export function ExportPanel() {
  const [status, setStatus] = useState<{ valid: boolean; problems: string[] } | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const running = job?.status === "queued" || job?.status === "running";

  const refresh = () => api.exportStatus().then(setStatus).catch((e) => setErr(e.message));
  useEffect(() => { refresh(); }, []);

  const start = async (fresh: boolean) => {
    setErr(null);
    try {
      const j = await api.batch(fresh);
      setJob(j);
      const done = await pollJob(j.id, setJob, 2000);
      if (done.status === "failed") setErr(done.error);
      refresh();
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-brand text-xl font-bold">Generate level1.csv and level2.csv</CardTitle>
        <CardDescription>
          Runs the same extraction and answering pipeline on every bill in <code>source/data/test/bills</code> and fills the official
          templates. The command-line equivalent is <code>python -m app.cli batch …</code> (see README).
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        <div className="flex flex-wrap gap-2">
          <Button className="bg-brand text-white shadow-md shadow-primary/30" onClick={() => start(false)} disabled={running}>{running ? <Loader2 className="animate-spin" /> : <Play />} Run batch (reuse cached results)</Button>
          <Button variant="outline" onClick={() => start(true)} disabled={running}>Fresh run (re-call all models)</Button>
        </div>
        {job && (
          <div className="rounded-xl border border-border/60 bg-background/50 p-3 font-mono text-xs">
            <div className="mb-1 font-sans text-sm">Job {job.id}: <b>{job.status}</b></div>
            <div className="max-h-48 overflow-auto whitespace-pre-wrap">{job.log.slice(-40).join("\n")}</div>
          </div>
        )}
        {err && <p className="flex items-start gap-1.5 text-destructive"><TriangleAlert className="mt-0.5 size-4 shrink-0" />{err}</p>}
        {status && (
          status.valid ? (
            <div className="flex flex-wrap gap-2">
              <a href={api.exportUrl("level1")} download><Button variant="secondary"><Download /> level1.csv</Button></a>
              <a href={api.exportUrl("level2")} download><Button variant="secondary"><Download /> level2.csv</Button></a>
              <span className="self-center text-xs text-emerald-700 dark:text-emerald-400">Both files are present and pass validation (rows, order, IDs, JSON schema, no blanks).</span>
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">Downloads appear once both files exist and pass validation. {status.problems.slice(0, 3).join(" · ")}</p>
          )
        )}
      </CardContent>
    </Card>
  );
}
