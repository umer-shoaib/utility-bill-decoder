"use client";

import { AlertTriangle, CalendarClock, Gauge, Receipt, Wallet } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import { fmtDate, fmtMonth, fmtNum, fmtPKR } from "@/lib/api";
import type { BillDetail } from "@/types/bill";

function Stat({ icon: Icon, label, value, sub, tone }: { icon: React.ElementType; label: string; value: string; sub?: string; tone?: "credit" | "due" }) {
  return (
    <Card className="gap-1 py-3">
      <CardContent className="px-4">
        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Icon className="size-3.5" /> {label}
        </div>
        <div className={`mt-1 text-xl font-semibold tabular-nums ${tone === "credit" ? "text-emerald-700 dark:text-emerald-400" : ""}`}>{value}</div>
        {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
      </CardContent>
    </Card>
  );
}

const FIELD_LABELS: [keyof NonNullable<BillDetail["level1"]>, string, "pkr" | "num" | "date" | "month" | "text"][] = [
  ["provider", "Provider", "text"], ["tariff", "Tariff", "text"], ["sanctioned_load_kw", "Sanctioned load (kW)", "num"],
  ["bill_month", "Bill month", "month"], ["reading_date", "Reading date", "date"], ["issue_date", "Issue date", "date"],
  ["due_date", "Due date", "date"], ["previous_reading", "Previous reading", "num"], ["current_reading", "Current reading", "num"],
  ["units_consumed", "Units consumed", "num"], ["total_charges", "Total charges", "pkr"], ["total_taxes", "Total taxes", "pkr"],
  ["current_bill", "Current bill", "pkr"], ["arrears", "Arrears / previous dues", "pkr"],
  ["payable_within_due_date", "Payable within due date", "pkr"], ["payable_after_due_date", "Payable after due date (highest)", "pkr"],
];

export function Overview({ bill }: { bill: BillDetail }) {
  const l1 = bill.level1!;
  const c = bill.classification;
  const payable = l1.payable_within_due_date;
  const credit = payable !== null && payable < 0;
  const subsidy = l1.charges.filter((x) => x.type === "subsidy").reduce((a, b) => a + b.amount, 0);
  const fmt = (k: (typeof FIELD_LABELS)[number]) => {
    const v = l1[k[0]] as number | string | null;
    if (v === null || v === undefined) return <span className="text-muted-foreground">not printed / unreadable</span>;
    if (k[2] === "pkr") return fmtPKR(v as number);
    if (k[2] === "num") return fmtNum(v as number);
    if (k[2] === "date") return fmtDate(v as string);
    if (k[2] === "month") return fmtMonth(v as string);
    return String(v);
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        {l1.provider && <Badge>{l1.provider}</Badge>}
        {l1.tariff && <Badge variant="outline">Tariff {l1.tariff}</Badge>}
        {c?.net_metering && <Badge className="bg-emerald-600 text-white">Net-metered (solar)</Badge>}
        {c?.time_of_use && <Badge variant="outline">Time-of-use registers</Badge>}
        {c?.protected && <Badge variant="outline">Protected</Badge>}
        {c?.commercial && <Badge variant="outline">Commercial</Badge>}
        {bill.details?.tariff_category && <Badge variant="secondary">{bill.details.tariff_category}</Badge>}
      </div>

      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Stat icon={Wallet} label={credit ? "Credit balance" : "Payable by due date"} value={fmtPKR(payable)} tone={credit ? "credit" : "due"}
          sub={credit ? "Nothing to pay — balance in your favour" : l1.payable_after_due_date !== null ? `After due date: ${fmtPKR(l1.payable_after_due_date)}` : undefined} />
        <Stat icon={Gauge} label="Units this month" value={l1.units_consumed !== null ? `${fmtNum(l1.units_consumed)} units` : "—"}
          sub={l1.units_consumed === null && (bill.details?.meter_registers?.length ?? 0) > 1 ? "Several registers, no single total" : undefined} />
        <Stat icon={Receipt} label="This month's bill" value={fmtPKR(l1.current_bill)}
          sub={subsidy ? `Includes subsidy ${fmtPKR(subsidy)}` : l1.arrears ? `Arrears ${fmtPKR(l1.arrears)}` : undefined} />
        <Stat icon={CalendarClock} label="Due date" value={fmtDate(l1.due_date)} sub={l1.bill_month ? `Bill for ${fmtMonth(l1.bill_month)}` : undefined} />
      </div>

      {(bill.unresolved?.length ?? 0) > 0 && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-100">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <span>
            These fields were read differently by the independent readers and could not be fully confirmed: <b>{bill.unresolved!.join(", ")}</b>.
            See the Verification tab.
          </span>
        </div>
      )}

      <Card className="py-0">
        <CardContent className="px-0">
          <Table>
            <TableBody>
              {FIELD_LABELS.map((k) => (
                <TableRow key={k[0]}>
                  <TableCell className="w-1/2 pl-4 text-muted-foreground">{k[1]}</TableCell>
                  <TableCell className="pr-4 font-medium tabular-nums">{fmt(k)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {(bill.details?.meter_registers?.length ?? 0) > 0 && (
        <Card className="py-0">
          <CardContent className="px-0">
            <div className="px-4 pt-3 text-sm font-medium">Meter readings as printed</div>
            <Table>
              <TableBody>
                <TableRow className="text-xs text-muted-foreground">
                  <TableCell className="pl-4">Register</TableCell><TableCell>MF</TableCell><TableCell>Previous</TableCell><TableCell>Current</TableCell><TableCell className="pr-4">Units</TableCell>
                </TableRow>
                {bill.details!.meter_registers.map((r, i) => (
                  <TableRow key={i} className="tabular-nums">
                    <TableCell className="pl-4">{r.label || `Row ${i + 1}`}</TableCell>
                    <TableCell>{r.multiplier ?? "—"}</TableCell>
                    <TableCell>{r.previous_reading ?? "—"}</TableCell>
                    <TableCell>{r.current_reading ?? "—"}</TableCell>
                    <TableCell className="pr-4">{r.units ?? "—"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {bill.details!.meter_registers.length > 1 && (
              <p className="px-4 pb-3 text-xs text-muted-foreground">
                Several registers are printed, so the single Level 1 previous/current reading is left empty (no single printed value).
              </p>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
