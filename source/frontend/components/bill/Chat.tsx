"use client";

import { useState } from "react";
import { Loader2, RotateCcw, Send, ShieldCheck, TriangleAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import type { AskResponse } from "@/types/bill";

const SUGGESTED = [
  "Is this a net-metered (solar) connection or a standard connection? How did you tell?",
  "Which month in the last 12 months had the highest units consumed?",
  "How much fuel adjustment am I being charged (shown as FPA or FCA on the bill), and for which month?",
  "If I don't pay on time, what late payment surcharges will be added?",
  "Am I consuming more units than in the same month last year?",
  "What are my average monthly units consumed, and how does this month compare?",
  "How many more units do I consume in summer (June-August) than in winter (December-February)?",
  "Looking at the payments for the 12 months shown on the bill, have I been paying every bill?",
  "Have my units consumed gone up or down over the last 3 months?",
  "Based on the 12 months trend, how many units should I expect to consume next month?",
  "If I wanted to spread my electricity cost evenly across the year, how much should I set aside each month?",
  "If I consume the same units as last month, what would my bill be roughly?",
  "How much of my bill is taxes?",
];

type Msg = { q: string; a?: AskResponse; error?: string; pending?: boolean };

export function Chat({ billId }: { billId: string }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const busy = msgs.some((m) => m.pending);

  const ask = async (q: string, idx?: number) => {
    const question = q.trim();
    if (!question || busy) return;
    const at = idx ?? msgs.length;
    setMsgs((m) => {
      const copy = [...m];
      copy[at] = { q: question, pending: true };
      return copy;
    });
    setText("");
    try {
      const a = await api.ask(billId, question);
      setMsgs((m) => m.map((x, i) => (i === at ? { q: question, a } : x)));
    } catch (e) {
      setMsgs((m) => m.map((x, i) => (i === at ? { q: question, error: (e as Error).message } : x)));
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-1.5">
        {SUGGESTED.map((s, i) => (
          <button key={s} type="button" disabled={busy} onClick={() => ask(s)}
            className="rounded-full border bg-background px-2.5 py-1 text-left text-xs hover:bg-muted disabled:opacity-50" title={s}>
            {i < 12 ? `Q${i + 1}: ` : ""}{s.length > 60 ? s.slice(0, 58) + "…" : s}
          </button>
        ))}
      </div>

      <div className="flex flex-col gap-3">
        {msgs.length === 0 && (
          <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
            Ask anything about this bill, or pick a suggested question. Answers use only what is printed on the bill; calculations are done by code and estimates are labelled.
          </p>
        )}
        {msgs.map((m, i) => (
          <div key={i} className="flex flex-col gap-1.5">
            <div className="self-end rounded-2xl rounded-br-sm bg-primary px-3 py-2 text-sm text-primary-foreground">{m.q}</div>
            <div className="max-w-[95%] self-start rounded-2xl rounded-bl-sm border bg-background px-3 py-2 text-sm">
              {m.pending && <span className="flex items-center gap-2 text-muted-foreground"><Loader2 className="size-4 animate-spin" /> Working it out from the bill…</span>}
              {m.error && (
                <div className="flex flex-col gap-2 text-destructive">
                  <span className="flex items-start gap-1.5"><TriangleAlert className="mt-0.5 size-4 shrink-0" />{m.error}</span>
                  <Button size="xs" variant="outline" className="self-start" onClick={() => ask(m.q, i)}><RotateCcw /> Retry</Button>
                </div>
              )}
              {m.a && (
                <>
                  <p className="leading-relaxed whitespace-pre-wrap">{m.a.answer}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                    <Badge variant="outline">{m.a.intent}</Badge>
                    <Badge variant="outline">{m.a.method}</Badge>
                    {m.a.verified ? (
                      <span className="flex items-center gap-1 text-emerald-700 dark:text-emerald-400"><ShieldCheck className="size-3.5" /> numbers checked against bill facts</span>
                    ) : (
                      <span className="flex items-center gap-1 text-amber-700"><TriangleAlert className="size-3.5" /> {m.a.problems.join("; ") || "unverified"}</span>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        ))}
      </div>

      <form className="sticky bottom-0 flex gap-2 bg-background/80 pt-2 backdrop-blur" onSubmit={(e) => { e.preventDefault(); ask(text); }}>
        <Textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. Why is my bill higher this month?"
          className="min-h-10 flex-1 resize-none" rows={1} maxLength={1000} aria-label="Your question"
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(text); } }} />
        <Button type="submit" disabled={busy || text.trim().length < 2} aria-label="Ask"><Send /> Ask</Button>
      </form>
    </div>
  );
}
