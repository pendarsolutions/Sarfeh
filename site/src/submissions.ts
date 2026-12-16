/**
 * What the submit page (/submit/) and the owner's page (/admin/) share: the shapes the submit service answers with
 * (docs/provider-submissions.md) and how to call it.
 */
import { localizeDigits } from "./format";
import type { Lang } from "./lang";
import { API } from "./links";

export type Status = "unverified" | "pending" | "approved" | "rejected";
export type Cpu = "shared" | "dedicated" | "not_stated";
export type TrafficMode = "unlimited" | "quota_download" | "quota_upload" | "quota_total";

export interface Plan {
  row: number;
  name: string;
  vcpu: string;
  ram_gb: string;
  disk_gb: string;
  disk_type: string | null;
  monthly_toman: string;
  traffic_gb: string | null;
  datacenter: string | null;
  order_url: string | null;
}
export interface Msg {
  message_fa: string;
  message_en: string;
}
/** A problem in the spreadsheet: `row` is its row number (the header is row 1), `column` the field name. */
export interface SheetIssue extends Msg {
  row: number | null;
  column: string | null;
}
/** A problem with a form field, by its path: "contact.email". */
export interface FieldIssue extends Msg {
  field: string;
}
export interface Preview {
  plans: Plan[];
  errors: SheetIssue[];
  warnings: SheetIssue[];
}
export interface Company {
  name_fa: string;
  name_en: string;
  website: string;
}
export interface Contact {
  name: string;
  email: string;
  phone: string;
}
export interface Terms {
  cpu: Cpu;
  traffic_mode: TrafficMode;
  overage_toman_per_gb: string | null;
  ipv4_included: number;
  ipv4_extra_toman: string | null;
  vat_included: boolean;
}
export interface SubmissionData {
  company: Company;
  contact: Contact;
  terms: Terms;
  note: string;
}
export interface Summary {
  id: string;
  status: Status;
  created_at: string;
  verified_at: string | null;
  decided_at: string | null;
  company: Company;
  contact: Contact;
  plans_count: number;
  provider_id: string;
  provider_exists: boolean;
}
export interface Diff {
  provider_id: string;
  exists: boolean;
  read_automatically: boolean;
  unchanged: number;
  new: string[];
  removed: string[];
  changed: { name: string; old_toman: string; new_toman: string; percent: string }[];
}
export interface ApproveResult {
  status: "approved";
  provider_id: string;
  plans: number;
  event: { new: number; changed: number; removed: number } | null;
  published: string[];
}
export interface RejectResult {
  status: "rejected";
  email_sent: boolean;
}
export interface Detail extends Summary {
  terms: Terms;
  note: string | null;
  admin_note: string | null;
  plans: Plan[];
  file_name: string | null;
  result: Partial<ApproveResult> & Partial<RejectResult> & Record<string, unknown> | null;
  diff: Diff | null;
}
export interface AdminStatus {
  email_configured: boolean;
  owner_alerts_configured: boolean;
  providers: { id: string; name_fa: string; name_en: string; read_automatically: boolean }[];
  /** each provider read from its own page (scripts/read_health.py): its failing or held run, if any */
  reads: ProviderRead[];
}

export interface ProviderRead {
  id: string;
  /** when the prices on the page were read (a live read, a saved copy or a price file) */
  read_on: string | null;
  from_file: string | null;
  /** the last live read that was understood; null for a provider never read live */
  last_ok: string | null;
  run: "failed" | "held" | null;
  count: number | null;
  since: string | null;
  last_error: string | null;
}

export const TEMPLATE_URL = `${API}template.xlsx`;
/** The service's limit on a spreadsheet (the edge proxy refuses bodies over 64 KB; a 300-plan template is ~20 KB),
 *  checked here too so a big file doesn't travel for nothing. A 413 can still come back, as JSON or as nginx's page. */
export const MAX_FILE_BYTES = 60 * 1024;
export const STATUSES: Status[] = ["unverified", "pending", "approved", "rejected"];

/** A call's outcome: the body as JSON when it has one, and the status, so a page can tell 413 from 422 from 429. */
export type Reply<T> =
  | { ok: true; status: number; data: T }
  | { ok: false; status: number; body: unknown }
  | { ok: false; status: 0; body: null };

export async function call<T>(path: string, init?: RequestInit): Promise<Reply<T>> {
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, { credentials: "same-origin", ...init });
  } catch {
    return { ok: false, status: 0, body: null };
  }
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* an error page from nginx, or nothing */
  }
  return res.ok ? { ok: true, status: res.status, data: body as T } : { ok: false, status: res.status, body };
}

/** JSON to an admin endpoint: a POST must say it is JSON (the service refuses anything else). */
export function postJson<T>(path: string, data: unknown): Promise<Reply<T>> {
  return call<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
}

const isMsg = (x: unknown): x is Msg => typeof x === "object" && x !== null && "message_fa" in x && "message_en" in x;

/** The message an error body carries, in the reader's language: {detail: {message_fa, message_en}}, a FastAPI
 *  string, or its list of validation errors. Null when there is none to show. */
export function errorText(body: unknown, lang: Lang): string | null {
  const detail = typeof body === "object" && body !== null && "detail" in body ? (body as { detail: unknown }).detail : body;
  if (isMsg(detail)) return lang === "fa" ? detail.message_fa : detail.message_en;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const parts = detail.map((d) => (typeof d === "object" && d !== null && "msg" in d ? String((d as { msg: unknown }).msg) : "")).filter(Boolean);
    return parts.length ? parts.join("; ") : null;
  }
  return null;
}

/** The `errors` list of a 422 body ({detail: {errors: [...]}}), split into form fields and spreadsheet rows. */
export function issuesOf(body: unknown): { fields: FieldIssue[]; sheet: SheetIssue[] } {
  const detail = typeof body === "object" && body !== null && "detail" in body ? (body as { detail: unknown }).detail : null;
  const list = typeof detail === "object" && detail !== null && "errors" in detail ? (detail as { errors: unknown }).errors : null;
  const fields: FieldIssue[] = [];
  const sheet: SheetIssue[] = [];
  if (Array.isArray(list)) {
    for (const item of list) {
      if (!isMsg(item)) continue;
      const it = item as Msg & { field?: unknown; row?: unknown; column?: unknown };
      if (typeof it.field === "string") fields.push({ field: it.field, message_fa: it.message_fa, message_en: it.message_en });
      else sheet.push({ row: typeof it.row === "number" ? it.row : null, column: typeof it.column === "string" ? it.column : null, message_fa: it.message_fa, message_en: it.message_en });
    }
  }
  return { fields, sheet };
}

export const say = (m: Msg, lang: Lang) => (lang === "fa" ? m.message_fa : m.message_en);
export const fill = (s: string, vars: Record<string, string>) => s.replace(/\{(\w+)\}/g, (_, k: string) => vars[k] ?? "");

/** Persian or Arabic digits and thousands separators typed into a number field, as plain ASCII digits. */
export function asciiNumber(s: string): string {
  return s
    .replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)))
    .replace(/[٬,\s]/g, "")
    .replace(/٫/g, ".")
    .trim();
}

/** A decimal as its reader writes it: "0.5" -> "۰٫۵". */
export function decimal(s: string, lang: Lang): string {
  return localizeDigits(lang === "fa" ? s.replace(".", "٫") : s, lang);
}

/** A moment, as it fell in Iran: date and time. */
export function momentInIran(iso: string, lang: Lang): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const locale = lang === "fa" ? "fa-IR-u-ca-persian" : "en-GB";
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tehran" }).format(d);
}
