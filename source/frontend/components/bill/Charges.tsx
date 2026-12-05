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

function LinesTable({ title, lines, total, totalLabel, emptyText }: { title: string; lines: LabeledLine[]; total: number | null; totalLabel: string; emptyText: string }) {
  return (
    <Card className="py-0">
      <CardHeader className="px-4 pt-4 pb-0">
        <CardTitle className="text-sm">{title}</CardTitle>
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
                <TableCell className="pl-4">
                  <div>{l.label}</div>
                  <div className="text-xs text-muted-foreground">{EXPLAIN[l.type]}</div>
                </TableCell>
                <TableCell><Badge variant="outline">{l.type}</Badge></TableCell>
                <TableCell className={`pr-4 text-right tabular-nums ${l.amount < 0 ? "text-emerald-700 dark:text-emerald-400" : ""}`}>{fmtPKR(l.amount)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
          <TableFooter>
            <TableRow>
              <TableCell colSpan={2} className="pl-4">{totalLabel}</TableCell>
              <TableCell className="pr-4 text-right tabular-nums">{fmtPKR(total)}</TableCell>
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
          <div><div className="text-xs text-muted-foreground">Taxes share of current bill</div><div className="font-semibold tabular-nums">{taxShare !== null ? `${taxShare.toFixed(1)}%` : "—"}</div></div>
        </CardContent>
      </Card>
      {d.late_payment?.length > 0 && (
        <Card className="py-0">
          <CardHeader className="px-4 pt-4 pb-0"><CardTitle className="text-sm">Late payment tiers (as printed)</CardTitle></CardHeader>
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
