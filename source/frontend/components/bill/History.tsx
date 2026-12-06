"use client";

import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fmtMonth, fmtNum, fmtPKR } from "@/lib/api";
import type { Analytics } from "@/types/bill";

export function History({ data, forecast }: { data: Analytics | null; forecast: string | null }) {
  if (!data) return <p className="text-sm text-muted-foreground">Loading history…</p>;
  const rows = data.history.map((h) => ({ ...h, label: fmtMonth(h.month), value: h.units ?? 0, missing: h.units === null }));
  const hasNeg = rows.some((r) => (r.units ?? 0) < 0);
  return (
    <div className="flex flex-col gap-4">
      <Card className="py-4">
        <CardHeader className="px-4 pb-0">
          <CardTitle className="text-sm">
            Consumption history printed on the bill {data.net_metering && <span className="font-normal text-muted-foreground">(net units: import − export)</span>}
          </CardTitle>
        </CardHeader>
        <CardContent className="px-2">
          {rows.length === 0 ? (
            <p className="px-2 text-sm text-muted-foreground">The bill does not print a consumption history.</p>
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer>
                <BarChart data={rows} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} className="stroke-border" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} interval={0} angle={-35} textAnchor="end" height={50} />
                  <YAxis tick={{ fontSize: 11 }} width={48} />
                  {hasNeg && <ReferenceLine y={0} stroke="currentColor" />}
                  <Tooltip
                    formatter={(v, _n, p) => [(p?.payload as { missing?: boolean })?.missing ? "not printed" : `${fmtNum(Number(v))} units`, "Units"]}
                    labelFormatter={(l, p) => `${l}${p?.[0]?.payload?.current ? " (current bill)" : ""}`}
                  />
                  <Bar dataKey="value" radius={[3, 3, 0, 0]}>
                    {rows.map((r) => (
                      <Cell key={r.month} fill={r.missing ? "#d4d4d8" : r.current ? "#d97706" : (r.units ?? 0) < 0 ? "#059669" : "#64748b"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
          <p className="px-2 text-xs text-muted-foreground">Orange bar = current bill month{hasNeg ? " · green = negative net units (more exported than imported)" : ""}.</p>
        </CardContent>
      </Card>

      {Object.keys(data.insights).length > 0 && (
        <Card className="gap-2 py-4">
          <CardContent className="flex flex-col gap-2 px-4 text-sm">
            {Object.entries(data.insights).map(([k, v]) => (<p key={k}>{v}</p>))}
            {forecast && <p className="rounded-md bg-muted p-2"><b>Forecast (estimate):</b> {forecast}</p>}
          </CardContent>
        </Card>
      )}

      <Card className="py-0">
        <CardHeader className="px-4 pt-4 pb-0"><CardTitle className="text-sm">Billing &amp; payment history (as printed)</CardTitle></CardHeader>
        <CardContent className="px-0">
          {data.payments.length === 0 ? (
            <p className="px-4 pb-4 text-sm text-muted-foreground">No payment records are printed on this bill.</p>
          ) : (
            <Table>
              <TableHeader><TableRow><TableHead className="pl-4">Month</TableHead><TableHead className="text-right">Billed</TableHead><TableHead className="text-right">Payment</TableHead><TableHead className="pr-4">Paid on</TableHead></TableRow></TableHeader>
              <TableBody>
                {data.payments.map((p, i) => (
                  <TableRow key={i} className="tabular-nums">
                    <TableCell className="pl-4">{fmtMonth(p.month)}</TableCell>
                    <TableCell className="text-right">{fmtPKR(p.billed)}</TableCell>
                    <TableCell className="text-right">{p.payment === null ? <span className="text-muted-foreground">blank</span> : fmtPKR(p.payment)}</TableCell>
                    <TableCell className="pr-4">{p.pay_date ?? "—"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
