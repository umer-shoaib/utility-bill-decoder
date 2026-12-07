"use client";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fmtPKR } from "@/lib/api";
import type { BillDetail, LabeledLine } from "@/types/bill";

const EXPLAIN: Record<string, string> = {
  energy: "Cost of the units you used (variable / slab charges).",
  fixed: "Fixed monthly charge based on sanctioned load, independent of units.",
  fpa: "Fuel price adjustment: a later correction for the actual fuel cost of an earlier month.",
  quarterly_adjustment: "Quarterly tariff adjustment set by the regulator.",
  surcharge: "Government surcharge (e.g. PHL / financing cost surcharge) per unit.",
  meter_rent: "Rent for the meter or service connection.",
  subsidy: "Government relief that reduces your bill (shown negative).",
  other: "Other charge printed in the charges section.",
  gst: "General sales tax on electricity (including GST on FPA).",
  electricity_duty: "Provincial electricity duty.",
  income_tax: "Advance income tax collected with the bill.",
  municipal_tax: "Municipal / local charge printed under taxes (e.g. KE MUCT).",
  other_tax: "Other tax or fee in the tax section (e.g. TV fee, extra/further tax).",
};

const TYPE_STYLE: Record<string, string> = {
  energy: "bg-violet-500/15 text-violet-700 dark:text-violet-300",
  fixed: "bg-indigo-500/15 text-indigo-700 dark:text-indigo-300",
  fpa: "bg-orange-500/15 text-orange-700 dark:text-orange-300",
  quarterly_adjustment: "bg-cyan-500/15 text-cyan-700 dark:text-cyan-300",
  surcharge: "bg-rose-500/15 text-rose-700 dark:text-rose-300",
  meter_rent: "bg-slate-500/15 text-slate-700 dark:text-slate-300",
  subsidy: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300",
  other: "bg-zinc-500/15 text-zinc-700 dark:text-zinc-300",
  gst: "bg-fuchsia-500/15 text-fuchsia-700 dark:text-fuchsia-300",
  electricity_duty: "bg-amber-500/20 text-amber-800 dark:text-amber-300",
  income_tax: "bg-sky-500/15 text-sky-700 dark:text-sky-300",
  municipal_tax: "bg-teal-500/15 text-teal-700 dark:text-teal-300",
  other_tax: "bg-pink-500/15 text-pink-700 dark:text-pink-300",
};

function LinesTable({ title, lines, total, totalLabel, emptyText }: { title: string; lines: LabeledLine[]; total: number | null; totalLabel: string; emptyText: string }) {
  return (
    <Card className="py-0">
      <CardHeader className="px-4 pt-4 pb-0">
        <CardTitle className="flex items-center gap-2 text-sm font-semibold"><span className="bg-brand size-2 rounded-full" aria-hidden />{title}</CardTitle>
      </CardHeader>
      <CardContent className="px-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Printed line</TableHead>
              <TableHead>Type</TableHead>
              <TableHead className="pr-4 text-right">Amount</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {lines.length === 0 && (
              <TableRow>
                <TableCell colSpan={3} className="pl-4 text-sm text-muted-foreground">{emptyText}</TableCell>
              </TableRow>
            )}
            {lines.map((l, i) => (
              <TableRow key={i}>
                <TableCell className="pl-4 whitespace-normal">
                  <div>{l.label}</div>
                  <div className="text-xs text-muted-foreground">{EXPLAIN[l.type]}</div>
                </TableCell>
                <TableCell className="w-px"><Badge className={`h-auto border-0 text-[11px] whitespace-nowrap ${TYPE_STYLE[l.type] ?? ""}`} title={l.type}>{l.type.replace(/_/g, " ")}</Badge></TableCell>
                <TableCell className={`pr-4 text-right tabular-nums ${l.amount < 0 ? "text-emerald-700 dark:text-emerald-400" : ""}`}>{fmtPKR(l.amount)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
          <TableFooter>
            <TableRow>
              <TableCell colSpan={2} className="pl-4 font-semibold">{totalLabel}</TableCell>
              <TableCell className="pr-4 text-right font-bold tabular-nums">{fmtPKR(total)}</TableCell>
            </TableRow>
          </TableFooter>
        </Table>
      </CardContent>
    </Card>
  );
}

export function Charges({ bill }: { bill: BillDetail }) {
  const l1 = bill.level1!;
  const d = bill.details!;
  const taxShare = l1.total_taxes !== null && l1.current_bill ? (l1.total_taxes / l1.current_bill) * 100 : null;
  return (
    <div className="flex flex-col gap-4">
      <LinesTable title="Charges" lines={d.charge_lines} total={l1.total_charges} totalLabel="Printed charges subtotal"
        emptyText="This bill prints only a summary (no itemised charge lines)." />
      <LinesTable title="Taxes and duties" lines={d.tax_lines} total={l1.total_taxes} totalLabel="Printed taxes subtotal"
        emptyText="Only a combined tax amount is printed (no itemised tax lines)." />
      <Card className="gap-2 py-4">
        <CardContent className="grid grid-cols-2 gap-3 px-4 text-sm md:grid-cols-4">
          <div><div className="text-xs text-muted-foreground">Current bill</div><div className="font-semibold tabular-nums">{fmtPKR(l1.current_bill)}</div></div>
          <div><div className="text-xs text-muted-foreground">Arrears / previous dues</div><div className="font-semibold tabular-nums">{fmtPKR(l1.arrears)}</div></div>
          <div><div className="text-xs text-muted-foreground">Payable within due date</div><div className="font-semibold tabular-nums">{fmtPKR(l1.payable_within_due_date)}</div></div>
          <div><div className="text-xs text-muted-foreground">Taxes share of current bill</div><div className="font-semibold tabular-nums">{taxShare !== null ? `${taxShare.toFixed(1)}%` : "—"}</div>
            {taxShare !== null && <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden><div className="bg-brand h-full rounded-full" style={{ width: `${Math.min(100, Math.max(0, taxShare))}%` }} /></div>}</div>
        </CardContent>
      </Card>
      {d.late_payment?.length > 0 && (
        <Card className="py-0">
          <CardHeader className="px-4 pt-4 pb-0"><CardTitle className="flex items-center gap-2 text-sm font-semibold"><span className="size-2 rounded-full bg-amber-500" aria-hidden />Late payment tiers (as printed)</CardTitle></CardHeader>
          <CardContent className="px-0">
            <Table>
              <TableHeader><TableRow><TableHead className="pl-4">Tier</TableHead><TableHead>Surcharge</TableHead><TableHead className="pr-4">Payable</TableHead></TableRow></TableHeader>
              <TableBody>
                {d.late_payment.map((t, i) => (
                  <TableRow key={i}><TableCell className="pl-4">{[t.label, t.deadline].filter(Boolean).join(" · ") || `Tier ${i + 1}`}</TableCell><TableCell className="tabular-nums">{t.surcharge ?? "—"}</TableCell><TableCell className="pr-4 tabular-nums">{t.payable ?? "—"}</TableCell></TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
