"use client";

import { CheckCircle2, CircleSlash, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Evidence } from "@/types/bill";

const STATUS_STYLE: Record<string, string> = {
  agreed: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-100",
  resolved: "bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-100",
  verified: "bg-indigo-100 text-indigo-900 dark:bg-indigo-950 dark:text-indigo-100",
  disputed: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
  uncertain: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
};

const show = (v: unknown) => {
  if (v === null || v === undefined) return "null";
  const s = typeof v === "string" ? v : JSON.stringify(v);
  return s.length > 80 ? s.slice(0, 80) + "…" : s;
};

export function Verification({ ev }: { ev: Evidence | null }) {
  if (!ev) return <p className="text-sm text-muted-foreground">Loading evidence…</p>;
  const fields = ["provider", "tariff", "sanctioned_load_kw", "bill_month", "reading_date", "issue_date", "due_date", "previous_reading",
    "current_reading", "units_consumed", "total_charges", "total_taxes", "current_bill", "arrears", "payable_within_due_date", "payable_after_due_date"];
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        Each value was read independently by {ev.candidates.length} AI reader(s) and checked against local OCR text and arithmetic rules.
        Agreement between models is not proof, so OCR support and rule checks are shown too. No confidence percentages are invented.
      </p>

      <Card className="py-0">
        <CardHeader className="px-4 pt-4 pb-0"><CardTitle className="text-sm">Field decisions</CardTitle></CardHeader>
        <CardContent className="px-0">
          <Table>
            <TableHeader><TableRow><TableHead className="pl-4">Field</TableHead><TableHead>Status</TableHead><TableHead>Readings (value ← readers)</TableHead><TableHead className="pr-4">OCR</TableHead></TableRow></TableHeader>
            <TableBody>
              {ev.decisions.map((d) => (
                <TableRow key={d.field} className="align-top">
                  <TableCell className="pl-4 font-mono text-xs">{d.field}</TableCell>
                  <TableCell><span className={`rounded px-1.5 py-0.5 text-xs ${STATUS_STYLE[d.status] ?? ""}`}>{d.status}</span></TableCell>
                  <TableCell className="max-w-md text-xs">
                    {d.alternatives?.map((a, i) => (
                      <div key={i} className={i === 0 ? "font-medium" : "text-muted-foreground"}>
                        {show(a.value)} <span className="text-muted-foreground">← {a.candidates.join(", ")}</span>
                      </div>
                    ))}
                    {d.disputed_months?.length ? <div>Disputed months: {d.disputed_months.join(", ")}</div> : null}
                    {d.disputed_cells?.length ? <div>Disputed cells: {d.disputed_cells.join(", ")}</div> : null}
                    {d.verification && (
                      <div className="mt-1 text-indigo-700 dark:text-indigo-300">
                        Crop re-check read “{d.verification.printed ?? "null"}” ({d.verification.confidence}){d.verification.accepted ? " — accepted" : " — not accepted"}
                      </div>
                    )}
                  </TableCell>
                  <TableCell className="pr-4 text-xs">{d.ocr_support ? (d.ocr_support >= 1 ? "found" : "partial") : "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card className="py-0">
        <CardHeader className="px-4 pt-4 pb-0"><CardTitle className="text-sm">Consistency checks</CardTitle></CardHeader>
        <CardContent className="flex flex-col gap-1.5 px-4 pb-4 text-sm">
          {ev.rules.map((r, i) => (
            <div key={i} className="flex items-start gap-2">
              {r.status === "pass" ? <CheckCircle2 className="mt-0.5 size-4 text-emerald-600" /> : r.status === "fail" ? <XCircle className="mt-0.5 size-4 text-amber-600" /> : <CircleSlash className="mt-0.5 size-4 text-muted-foreground" />}
              <span><span className="font-mono text-xs">{r.rule}</span> — <span className="text-muted-foreground">{r.detail}</span></span>
            </div>
          ))}
          <p className="mt-1 text-xs text-muted-foreground">A failed check is a flag, not a correction: printed values are never changed to make totals add up.</p>
        </CardContent>
      </Card>

      <Card className="py-0">
        <CardHeader className="px-4 pt-4 pb-0"><CardTitle className="text-sm">Reader comparison</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto px-0">
          <Table>
            <TableHeader><TableRow><TableHead className="pl-4">Field</TableHead>{ev.candidates.map((c, i) => <TableHead key={`${c.role}-${c.source}-${i}`}><Badge variant="outline">{c.role}</Badge> <span className="font-mono text-[11px]">{c.source}</span></TableHead>)}</TableRow></TableHeader>
            <TableBody>
              {fields.map((f) => {
                const vals = ev.candidates.map((c) => show(c.level1[f]));
                const differ = new Set(vals).size > 1;
                return (
                  <TableRow key={f} className={differ ? "bg-amber-50 dark:bg-amber-950/40" : ""}>
                    <TableCell className="pl-4 font-mono text-xs">{f}</TableCell>
                    {vals.map((v, i) => <TableCell key={i} className="text-xs tabular-nums">{v}</TableCell>)}
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {(ev.errors.length > 0 || ev.uncertain_fields_reported.length > 0) && (
        <Card className="gap-1 py-4">
          <CardContent className="px-4 text-xs">
            {ev.uncertain_fields_reported.length > 0 && <p>Readers flagged as hard to read: {ev.uncertain_fields_reported.join(", ")}</p>}
            {ev.errors.map((e, i) => <p key={i} className="text-amber-700">{e.stage}: {e.error}</p>)}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
