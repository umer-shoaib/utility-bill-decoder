export type ChargeItem = { type: string; amount: number };

export type Level1 = {
  provider: "KE" | "LESCO" | "IESCO" | null;
  tariff: string | null;
  sanctioned_load_kw: number | null;
  bill_month: string | null;
  reading_date: string | null;
  issue_date: string | null;
  due_date: string | null;
  previous_reading: number | null;
  current_reading: number | null;
  units_consumed: number | null;
  charges: ChargeItem[];
  total_charges: number | null;
  taxes: ChargeItem[];
  total_taxes: number | null;
  current_bill: number | null;
  arrears: number | null;
  payable_within_due_date: number | null;
  payable_after_due_date: number | null;
};

export type Classification = {
  provider: string | null;
  profile: string;
  layout: string;
  net_metering: boolean;
  net_metering_evidence: string[];
  time_of_use: boolean;
  protected: boolean;
  commercial: boolean;
  register_count: number;
};

export type LabeledLine = { label: string; type: string; amount: number };

export type BillDetail = {
  bill_id: string;
  status: "uploaded" | "succeeded" | "failed";
  run_id?: string;
  image_url: string;
  image?: { width: number; height: number; format: string; metrics: Record<string, number | boolean> };
  config?: Record<string, unknown>;
  errors?: { stage: string; error: string }[];
  level1?: Level1;
  classification?: Classification;
  unresolved?: string[];
  duration_ms?: number;
  details?: {
    tariff_category: string | null;
    customer_type: string | null;
    connected_load: string | null;
    net_charges: string | null;
    meter_registers: { label: string | null; multiplier: string | null; previous_reading: string | null; current_reading: string | null; units: string | null; mdi: string | null }[];
    late_payment: { label: string | null; deadline: string | null; surcharge: string | null; payable: string | null }[];
    fpa: { label: string | null; period: string | null; amount: string | null; where: string | null }[];
    charge_lines: LabeledLine[];
    tax_lines: LabeledLine[];
    other_facts: { label: string | null; value: string | null }[] | null;
  };
};

export type Job = {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed";
  stage: string;
  log: string[];
  error: string | null;
  result: Record<string, unknown> | null;
  bill_id?: string | null;
};

export type Decision = {
  field: string;
  status: string;
  chosen_from?: string[];
  ocr_support?: number;
  alternatives?: { value: unknown; candidates: string[]; votes: number; ocr_support: number; rule_balance: number; score: number }[];
  verification?: { printed: string | null; confidence: string; accepted: boolean; crop_box?: number[] };
  disputed_months?: string[];
  disputed_cells?: string[];
};

export type Evidence = {
  decisions: Decision[];
  rules: { rule: string; status: "pass" | "fail" | "skip"; detail: string }[];
  candidates: { source: string; role: string; variant: string; level1: Record<string, unknown> }[];
  unresolved: string[];
  stages: { stage: string; [k: string]: unknown }[];
  errors: { stage: string; error: string }[];
  uncertain_fields_reported: string[];
};

export type Analytics = {
  history: { month: string; units: number | null; current: boolean }[];
  payments: { month: string | null; billed: number | null; payment: number | null; pay_date: string | null }[];
  net_metering: boolean;
  insights: Record<string, string>;
  bill_month: string | null;
};

export type AskResponse = {
  answer: string;
  intent: string;
  method: string;
  verified: boolean;
  problems: string[];
  assumptions?: string[];
};

export type Health = {
  status: string;
  keys: { openai: boolean };
  roles: { name: string; model: string; purpose: string }[];
  models: Record<string, string | null>;
  ocr_available: boolean;
  warnings: string[];
  privacy_notice: string;
};

export type Sample = { dataset: string; bill_id: string; filename: string; processed: boolean };
