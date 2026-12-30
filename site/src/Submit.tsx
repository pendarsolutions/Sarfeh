/**
 * Where a provider puts its prices on the price page (docs/provider-submissions.md): who it is, its terms, a filled
 * spreadsheet that the service checks on the spot, then a confirmation email and the owner's review.
 */
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Icon } from "./Icon";
import { localizeDigits } from "./format";
import { PlanTable, IssueList, Shell } from "./Shell";
import { useT, type Key } from "./strings";
import {
  MAX_FILE_BYTES,
  TEMPLATE_URL,
  asciiNumber,
  call,
  errorText,
  fill,
  issuesOf,
  say,
  type Cpu,
  type FieldIssue,
  type Preview,
  type SheetIssue,
  type SubmissionData,
  type TrafficMode,
} from "./submissions";

const CPUS: [Cpu, Key][] = [
  ["shared", "sbCpuShared"],
  ["dedicated", "sbCpuDedicated"],
  ["not_stated", "sbCpuNotStated"],
];
const TRAFFIC: [TrafficMode, Key, Key][] = [
  ["unlimited", "sbTrafficUnlimited", "sbTrafficUnlimitedHint"],
  ["quota_download", "sbTrafficDownload", "sbTrafficDownloadHint"],
  ["quota_upload", "sbTrafficUpload", "sbTrafficUploadHint"],
  ["quota_total", "sbTrafficTotal", "sbTrafficTotalHint"],
];

type Form = {
  name_fa: string;
  name_en: string;
  website: string;
  contact_name: string;
  email: string;
  phone: string;
  cpu: Cpu;
  traffic_mode: TrafficMode | null;
  overage: string;
  ipv4_included: string;
  ipv4_extra: string;
  vat: "yes" | "no" | null;
  note: string;
};
const EMPTY: Form = {
  name_fa: "",
  name_en: "",
  website: "",
  contact_name: "",
  email: "",
  phone: "",
  cpu: "not_stated",
  traffic_mode: null,
  overage: "",
  ipv4_included: "1",
  ipv4_extra: "",
  vat: null,
  note: "",
};
/** form field -> the path the service names it by in a 422 */
const PATHS: Record<string, keyof Form> = {
  "company.name_fa": "name_fa",
  "company.name_en": "name_en",
  "company.website": "website",
  "contact.name": "contact_name",
  "contact.email": "email",
  "contact.phone": "phone",
  "terms.cpu": "cpu",
  "terms.traffic_mode": "traffic_mode",
  "terms.overage_toman_per_gb": "overage",
  "terms.ipv4_included": "ipv4_included",
  "terms.ipv4_extra_toman": "ipv4_extra",
  "terms.vat_included": "vat",
  note: "note",
};

type Sent = { id: string; email_sent: boolean; email: string };
type Checked = { state: "idle" } | { state: "checking" } | { state: "done"; preview: Preview } | { state: "failed"; message: string };

/** "example.ir" -> "https://example.ir": the address bar's habit of leaving the scheme off shouldn't be a mistake. */
const withScheme = (url: string) => (url && !/^[a-z][a-z0-9+.-]*:\/\//i.test(url.trim()) ? `https://${url.trim()}` : url.trim());
const orNull = (s: string) => (asciiNumber(s) === "" ? null : asciiNumber(s));

function Field({ id, label, hint, error, children }: { id: string; label: string; hint?: string; error?: string; children: ReactNode }) {
  return (
    <div className="sb-field">
      <label htmlFor={id}>{label}</label>
      {children}
      {hint && (
        <p className="note" id={`${id}-hint`}>
          {hint}
        </p>
      )}
      {error && (
        <p className="sb-error" id={`${id}-error`} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function Submit() {
  const { t, lang } = useT();
  const [form, setForm] = useState<Form>(EMPTY);
  const [file, setFile] = useState<File | null>(null);
  const [checked, setChecked] = useState<Checked>({ state: "idle" });
  const [fieldIssues, setFieldIssues] = useState<FieldIssue[]>([]);
  const [sheetIssues, setSheetIssues] = useState<SheetIssue[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState<Sent | null>(null);
  const asked = useRef(0);
  const verified = new URLSearchParams(window.location.search).get("verified");

  const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm((f) => ({ ...f, [key]: value }));
  const errorFor = (key: keyof Form) => {
    const hit = fieldIssues.find((i) => PATHS[i.field] === key);
    return hit ? say(hit, lang) : undefined;
  };
  const unplaced = fieldIssues.filter((i) => !PATHS[i.field]);
  const described = (id: string, hint: boolean) =>
    [hint ? `${id}-hint` : "", errorFor(id as keyof Form) ? `${id}-error` : ""].filter(Boolean).join(" ") || undefined;

  // the file is checked as soon as it's chosen, and again when the traffic terms change what the traffic column means
  useEffect(() => {
    if (!file || !form.traffic_mode) {
      setChecked({ state: "idle" });
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setChecked({ state: "failed", message: t("sbTooBig") });
      return;
    }
    const mine = ++asked.current;
    setChecked({ state: "checking" });
    setSheetIssues([]);
    const body = new FormData();
    body.append("file", file);
    body.append("traffic_mode", form.traffic_mode);
    void call<Preview>("preview", { method: "POST", body }).then((r) => {
      if (mine !== asked.current) return; // a newer file or setting has been asked about since
      if (r.ok) setChecked({ state: "done", preview: r.data });
      else setChecked({ state: "failed", message: failure(r.status, r.body) });
    });
    // `t` changes with the language only; a re-check then isn't needed
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file, form.traffic_mode]);

  function failure(status: number, body: unknown): string {
    if (status === 0) return t("sbNetwork");
    if (status === 413) return t("sbTooBig");
    if (status === 429) return t("sbTooMany");
    return errorText(body, lang) ?? (status >= 500 ? t("sbServerError") : t("sbFileFailed"));
  }

  const preview = checked.state === "done" ? checked.preview : null;
  const sheetErrors = [...(preview?.errors ?? []), ...sheetIssues];
  const ready = Boolean(file && preview && preview.plans.length > 0 && sheetErrors.length === 0);

  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setProblem(null);
    setFieldIssues([]);
    if (!e.currentTarget.reportValidity()) return;
    if (!ready || !file || !form.traffic_mode || !form.vat) {
      setProblem(t("sbSubmitBlocked"));
      return;
    }
    const data: SubmissionData = {
      company: { name_fa: form.name_fa.trim(), name_en: form.name_en.trim(), website: withScheme(form.website) },
      contact: { name: form.contact_name.trim(), email: form.email.trim(), phone: form.phone.trim() },
      terms: {
        cpu: form.cpu,
        traffic_mode: form.traffic_mode,
        overage_toman_per_gb: form.traffic_mode === "unlimited" ? null : orNull(form.overage),
        ipv4_included: Number(asciiNumber(form.ipv4_included) || "0"),
        ipv4_extra_toman: orNull(form.ipv4_extra),
        vat_included: form.vat === "yes",
      },
      note: form.note.trim(),
    };
    const body = new FormData();
    body.append("file", file);
    body.append("data", JSON.stringify(data));
    setSending(true);
    const r = await call<{ id: string; status: string; email_sent: boolean }>("submissions", { method: "POST", body });
    setSending(false);
    if (r.ok) {
      setSent({ id: r.data.id, email_sent: r.data.email_sent, email: data.contact.email });
      window.scrollTo({ top: 0 });
      return;
    }
    if (r.status === 422) {
      const { fields, sheet } = issuesOf(r.body);
      setFieldIssues(fields);
      setSheetIssues(sheet);
      setProblem(fields.length || sheet.length ? t("sbFixFields") : (errorText(r.body, lang) ?? t("sbServerError")));
      return;
    }
    setProblem(failure(r.status, r.body));
  }

  const n = (v: number) => localizeDigits(String(v), lang);

  return (
    <Shell current="submit">
      <div className="pr-head">
        <h1>{t("sbTitle")}</h1>
        <p>{t("sbLead")}</p>
        <p className="note">{t("sbLeadNote")}</p>
      </div>

      {verified === "1" && (
        <p className="sb-notice sb-notice-good" role="status">
          {t("sbVerifiedOk")}
        </p>
      )}
      {verified === "0" && (
        <p className="sb-notice sb-notice-warn" role="status">
          {t("sbVerifiedBad")}
        </p>
      )}

      {sent ? (
        <section className="sb-notice sb-notice-good sb-sent" role="status" aria-live="polite">
          <p>{sent.email_sent ? fill(t("sbSentEmail"), { email: sent.email }) : t("sbSentNoEmail")}</p>
          <p className="note">{fill(t("sbSentRef"), { id: sent.id })}</p>
        </section>
      ) : (
        <form className="sb-form" onSubmit={send}>
          <section className="sb-section" aria-labelledby="sb-company">
            <h2 id="sb-company">{t("sbCompanyTitle")}</h2>
            <div className="sb-grid">
              <Field id="name_fa" label={t("sbNameFa")} error={errorFor("name_fa")}>
                <input id="name_fa" name="name_fa" required dir="rtl" autoComplete="organization" value={form.name_fa}
                  aria-invalid={Boolean(errorFor("name_fa")) || undefined} aria-describedby={described("name_fa", false)}
                  onChange={(e) => set("name_fa", e.target.value)} />
              </Field>
              <Field id="name_en" label={t("sbNameEn")} error={errorFor("name_en")}>
                <input id="name_en" name="name_en" required dir="ltr" value={form.name_en}
                  aria-invalid={Boolean(errorFor("name_en")) || undefined} aria-describedby={described("name_en", false)}
                  onChange={(e) => set("name_en", e.target.value)} />
              </Field>
              <Field id="website" label={t("sbWebsite")} error={errorFor("website")}>
                <input id="website" name="website" required dir="ltr" inputMode="url" autoComplete="url" placeholder="https://example.ir"
                  value={form.website} aria-invalid={Boolean(errorFor("website")) || undefined} aria-describedby={described("website", false)}
                  onChange={(e) => set("website", e.target.value)} />
              </Field>
            </div>
            <h3 className="sb-subhead">{t("sbContactTitle")}</h3>
            <div className="sb-grid">
              <Field id="contact_name" label={t("sbContactName")} error={errorFor("contact_name")}>
                <input id="contact_name" name="contact_name" required autoComplete="name" value={form.contact_name}
                  aria-invalid={Boolean(errorFor("contact_name")) || undefined} aria-describedby={described("contact_name", false)}
                  onChange={(e) => set("contact_name", e.target.value)} />
              </Field>
              <Field id="email" label={t("sbEmail")} hint={t("sbEmailHint")} error={errorFor("email")}>
                <input id="email" name="email" type="email" required dir="ltr" autoComplete="email" value={form.email}
                  aria-invalid={Boolean(errorFor("email")) || undefined} aria-describedby={described("email", true)}
                  onChange={(e) => set("email", e.target.value)} />
              </Field>
              <Field id="phone" label={t("sbPhone")} error={errorFor("phone")}>
                <input id="phone" name="phone" type="tel" dir="ltr" autoComplete="tel" value={form.phone}
                  aria-invalid={Boolean(errorFor("phone")) || undefined} aria-describedby={described("phone", false)}
                  onChange={(e) => set("phone", e.target.value)} />
              </Field>
            </div>
          </section>

          <section className="sb-section" aria-labelledby="sb-terms">
            <h2 id="sb-terms">{t("sbTermsTitle")}</h2>
            <p className="note">{t("sbTermsLead")}</p>

            <fieldset className="sb-options">
              <legend>{t("sbCpu")}</legend>
              <div className="pr-chips">
                {CPUS.map(([value, key]) => (
                  <label key={value} className="pr-chip">
                    <input type="radio" name="cpu" value={value} checked={form.cpu === value} onChange={() => set("cpu", value)} />
                    <span>{t(key)}</span>
                  </label>
                ))}
              </div>
              {errorFor("cpu") && <p className="sb-error" role="alert">{errorFor("cpu")}</p>}
            </fieldset>

            <fieldset className="sb-options">
              <legend>{t("sbTraffic")}</legend>
              <div className="sb-radios">
                {TRAFFIC.map(([value, key, hint]) => (
                  <label key={value} className="sb-radio">
                    <input type="radio" name="traffic_mode" value={value} required checked={form.traffic_mode === value}
                      onChange={() => set("traffic_mode", value)} />
                    <span>
                      <strong>{t(key)}</strong>
                      <span className="note">{t(hint)}</span>
                    </span>
                  </label>
                ))}
              </div>
              {errorFor("traffic_mode") && <p className="sb-error" role="alert">{errorFor("traffic_mode")}</p>}
            </fieldset>

            <div className="sb-grid">
              {form.traffic_mode && form.traffic_mode !== "unlimited" && (
                <Field id="overage" label={t("sbOverage")} error={errorFor("overage")}>
                  <input id="overage" name="overage" inputMode="numeric" dir="ltr" value={form.overage}
                    aria-invalid={Boolean(errorFor("overage")) || undefined} aria-describedby={described("overage", false)}
                    onChange={(e) => set("overage", e.target.value)} />
                </Field>
              )}
              <Field id="ipv4_included" label={t("sbIpv4")} error={errorFor("ipv4_included")}>
                <input id="ipv4_included" name="ipv4_included" inputMode="numeric" dir="ltr" required pattern="\s*[0-9۰-۹٠-٩]{1,2}\s*"
                  value={form.ipv4_included} aria-invalid={Boolean(errorFor("ipv4_included")) || undefined}
                  aria-describedby={described("ipv4_included", false)} onChange={(e) => set("ipv4_included", e.target.value)} />
              </Field>
              <Field id="ipv4_extra" label={t("sbIpv4Extra")} error={errorFor("ipv4_extra")}>
                <input id="ipv4_extra" name="ipv4_extra" inputMode="numeric" dir="ltr" value={form.ipv4_extra}
                  aria-invalid={Boolean(errorFor("ipv4_extra")) || undefined} aria-describedby={described("ipv4_extra", false)}
                  onChange={(e) => set("ipv4_extra", e.target.value)} />
              </Field>
            </div>

            <fieldset className="sb-options">
              <legend>{t("sbVat")}</legend>
              <div className="sb-radios">
                {(["yes", "no"] as const).map((v) => (
                  <label key={v} className="sb-radio">
                    <input type="radio" name="vat" value={v} required checked={form.vat === v} onChange={() => set("vat", v)} />
                    <span>
                      <strong>{t(v === "yes" ? "sbVatIncluded" : "sbVatExcluded")}</strong>
                    </span>
                  </label>
                ))}
              </div>
              {errorFor("vat") && <p className="sb-error" role="alert">{errorFor("vat")}</p>}
            </fieldset>
          </section>

          <section className="sb-section" aria-labelledby="sb-file">
            <h2 id="sb-file">{t("sbFileTitle")}</h2>
            <p className="note">{t("sbFileLead")}</p>
            <p>
              <a className="btn" href={TEMPLATE_URL} download>
                <Icon name="file" /> {t("sbTemplate")}
              </a>
            </p>
            <Field id="file" label={t("sbFileLabel")}>
              <input id="file" name="file" type="file" required accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </Field>

            <div className="sb-check" aria-live="polite">
              {file && !form.traffic_mode && <p className="note">{t("sbPickTrafficFirst")}</p>}
              {checked.state === "checking" && <p className="note">{t("sbChecking")}</p>}
              {checked.state === "failed" && (
                <p className="sb-error" role="alert">
                  {checked.message}
                </p>
              )}
              {preview && (
                <>
                  <p className={sheetErrors.length ? "sb-error" : "sb-ok"}>
                    {fill(t("sbPlansFound"), { n: n(preview.plans.length) })}
                    {/* not a middle dot in Persian: before a Persian digit it reads as a zero */}
                    {lang === "fa" ? "؛ " : " · "}
                    {sheetErrors.length ? fill(t("sbHasErrors"), { n: n(sheetErrors.length) }) : t("sbNoErrors")}
                  </p>
                  {sheetErrors.filter((i) => i.row === null).length > 0 && (
                    <IssueList issues={sheetErrors.filter((i) => i.row === null)} className="sb-issues-bad" />
                  )}
                  {preview.warnings.filter((i) => i.row === null).length > 0 && (
                    <div>
                      <h3 className="sb-subhead">{t("sbWarnings")}</h3>
                      <IssueList issues={preview.warnings.filter((i) => i.row === null)} />
                    </div>
                  )}
                  {(preview.plans.length > 0 || sheetErrors.some((i) => i.row !== null)) && (
                    <PlanTable plans={preview.plans} issues={[...sheetErrors, ...preview.warnings].filter((i) => i.row !== null)}
                      caption={fill(t("sbPlansFound"), { n: n(preview.plans.length) })} />
                  )}
                </>
              )}
            </div>
          </section>

          <section className="sb-section" aria-labelledby="sb-send">
            <h2 id="sb-send" className="sr-only">
              {t("sbSubmit")}
            </h2>
            <Field id="note" label={t("sbNote")} error={errorFor("note")}>
              <textarea id="note" name="note" rows={3} maxLength={2000} value={form.note} onChange={(e) => set("note", e.target.value)} />
            </Field>
            <div className="sb-actions" aria-live="polite">
              <button type="submit" className="btn btn-primary btn-lg" disabled={sending || !ready} aria-busy={sending || undefined}>
                {sending ? t("sbSending") : t("sbSubmit")}
              </button>
              {!ready && !sending && <p className="note">{t("sbSubmitBlocked")}</p>}
            </div>
            {problem && (
              <div className="sb-notice sb-notice-bad" role="alert">
                <p>{problem}</p>
                {unplaced.length > 0 && (
                  <ul>
                    {unplaced.map((i) => (
                      <li key={i.field}>{say(i, lang)}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            <p className="note">{t("sbPrivacy")}</p>
          </section>
        </form>
      )}
    </Shell>
  );
}
