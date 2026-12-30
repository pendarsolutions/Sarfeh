/**
 * Customers' experiences of a provider, a tab of the price page: what was approved (experiences.json, written by the
 * submit service: apps/submit/finops_submit/experience.py), and the form a customer writes theirs with. Nothing a
 * visitor sends is shown before the owner has read it; a provider answers under an experience the same way.
 */
import { createContext, useContext, useId, useMemo, useState, type CSSProperties, type FormEvent } from "react";
import { ProviderLogo } from "./Logo";
import { localizeDigits } from "./format";
import type { Lang } from "./lang";
import { useT, type Key } from "./strings";
import { errorText, fill, issuesOf, postJson, say, type FieldIssue } from "./submissions";

export type Mark = "stability" | "support" | "billing";
type Service = "server_small" | "server_medium" | "server_large" | "paas" | "other";
type Tenure = "under_3_months" | "3_to_12_months" | "over_a_year";
export interface Experience {
  id: string;
  name: string;
  /** the day it was written, UTC: only its month is shown */
  written_on: string;
  service: Service;
  tenure: Tenure;
  stability: number;
  support: number;
  billing: number;
  text: string;
  reply: { text: string; written_on: string } | null;
}
interface ProviderExperiences {
  count: number;
  /** each mark's mean to one decimal, worked out by the service; null until there are `average_from` experiences */
  average: Record<Mark, string> | null;
  items: Experience[];
}
export interface ExperiencesFile {
  schema: number;
  average_from: number;
  providers: Record<string, ProviderExperiences>;
}
type Names = Record<string, { name_fa: string; name_en: string }>;

export const MARKS: Mark[] = ["stability", "support", "billing"];
export const MARK_KEY: Record<Mark, Key> = { stability: "xpStability", support: "xpSupport", billing: "xpBilling" };
export const SERVICE_KEY: Record<Service, Key> = {
  server_small: "xpServiceSmall",
  server_medium: "xpServiceMedium",
  server_large: "xpServiceLarge",
  paas: "xpServicePaas",
  other: "xpServiceOther",
};
export const TENURE_KEY: Record<Tenure, Key> = { under_3_months: "xpTenureShort", "3_to_12_months": "xpTenureMid", over_a_year: "xpTenureLong" };
const MARK_WORD: Key[] = ["xpMark1", "xpMark2", "xpMark3", "xpMark4", "xpMark5"];
const TEXT_MAX = 400;
const REPLY_MAX = 600;
const SHOWN_FIRST = 5;

/** How an offer on the price list reaches this tab: how many experiences each provider has, and the way in. */
export const ExperienceLinks = createContext<{ counts: Record<string, number>; open: (id: string) => void; href: (id: string) => string } | null>(null);

/** The line under an offer: its provider's experiences, or an invitation to write the first. */
export function ExperienceLink({ id }: { id: string }) {
  const links = useContext(ExperienceLinks);
  const { t, lang } = useT();
  if (!links) return null;
  const count = links.counts[id] ?? 0;
  return (
    <a
      className="pr-xp"
      href={links.href(id)}
      onClick={(e) => {
        e.preventDefault();
        links.open(id);
      }}
    >
      {count > 0 ? fill(t(count === 1 ? "xpOfferLink1" : "xpOfferLink"), { n: localizeDigits(String(count), lang) }) : t("xpOfferWrite")}
    </a>
  );
}

/** The month a day fell in, as its reader writes it: آذر ۱۴۰۵, December 2026. */
function month(day: string, lang: Lang): string {
  const d = new Date(`${day}T12:00:00Z`);
  if (Number.isNaN(d.getTime())) return day;
  return new Intl.DateTimeFormat(lang === "fa" ? "fa-IR-u-ca-persian" : "en-GB", { year: "numeric", month: "long", timeZone: "Asia/Tehran" }).format(d);
}

/** A mark out of five as five bricks; an average fills its last brick in part. */
export function Bricks({ value, label }: { value: number; label?: string }) {
  return (
    <span className="xp-bricks" role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      {[1, 2, 3, 4, 5].map((i) => (
        <i key={i} style={{ "--fill": Math.max(0, Math.min(1, value - (i - 1))) } as CSSProperties} />
      ))}
    </span>
  );
}

function OneExperience({ e, provider, showProvider }: { e: Experience; provider: { id: string; name: string }; showProvider?: boolean }) {
  const { t, lang } = useT();
  const [answering, setAnswering] = useState(false);
  const outOf = (v: number) => fill(t("xpOutOf"), { x: localizeDigits(String(v), lang) });
  return (
    <li className="xp-item">
      <div className="xp-who">
        <strong>
          <bdi>{e.name}</bdi>
        </strong>
        {showProvider && (
          <span className="xp-about">
            <ProviderLogo id={provider.id} size={18} />
            {provider.name}
          </span>
        )}
        <time dateTime={e.written_on}>{month(e.written_on, lang)}</time>
      </div>
      <p className="xp-facts">
        <span className="badge">{t(SERVICE_KEY[e.service] ?? "xpServiceOther")}</span>
        <span className="badge">{t(TENURE_KEY[e.tenure] ?? "xpTenureShort")}</span>
      </p>
      <p className="xp-text" dir="auto">
        {e.text}
      </p>
      <p className="xp-marks">
        {MARKS.map((m) => (
          <span key={m}>
            {t(MARK_KEY[m])} <Bricks value={e[m]} label={outOf(e[m])} />
          </span>
        ))}
      </p>
      {e.reply ? (
        <div className="xp-reply">
          <div className="xp-who">
            <strong>{provider.name}</strong>
            <span className="badge badge-good">{t("xpReplyBadge")}</span>
            <time dateTime={e.reply.written_on}>{month(e.reply.written_on, lang)}</time>
          </div>
          <p className="xp-text" dir="auto">
            {e.reply.text}
          </p>
        </div>
      ) : answering ? (
        <AnswerForm id={e.id} onClose={() => setAnswering(false)} />
      ) : (
        <button type="button" className="xp-answer-link" onClick={() => setAnswering(true)}>
          {t("xpAnswer")}
        </button>
      )}
    </li>
  );
}

/** What went wrong with a send, in words: the service's own message, or that it couldn't be reached. */
function useSend() {
  const { t, lang } = useT();
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [issues, setIssues] = useState<FieldIssue[]>([]);
  const send = async (path: string, data: unknown) => {
    setBusy(true);
    setFailed(null);
    setIssues([]);
    const r = await postJson<{ status: string }>(path, data);
    setBusy(false);
    if (r.ok) return setSent(true);
    const fields = issuesOf(r.body).fields;
    setIssues(fields);
    setFailed(r.status === 0 ? t("sbNetwork") : fields.length ? t("xpFix") : (errorText(r.body, lang) ?? String(r.status)));
  };
  const issue = (field: string) => {
    const found = issues.find((i) => i.field === field);
    return found ? say(found, lang) : null;
  };
  /** A field that was changed no longer shows what was wrong with what it held. */
  const forget = (field: string) => setIssues((was) => (was.some((i) => i.field === field) ? was.filter((i) => i.field !== field) : was));
  return { busy, sent, failed, issue, forget, send };
}

/** A field no person sees or reaches: a robot fills it in, and the service then keeps nothing. */
function Trap({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <div className="xp-trap" aria-hidden>
      <label>
        Website
        <input type="text" name="website" tabIndex={-1} autoComplete="off" value={value} onChange={(e) => onChange(e.target.value)} />
      </label>
    </div>
  );
}

function AnswerForm({ id, onClose }: { id: string; onClose: () => void }) {
  const { t } = useT();
  const uid = useId();
  const { busy, sent, failed, issue, forget, send } = useSend();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [text, setText] = useState("");
  const [trap, setTrap] = useState("");
  if (sent)
    return (
      <p className="sb-notice sb-notice-good" role="status">
        {t("xpAnswerSent")}
      </p>
    );
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void send(`experiences/${id}/reply`, { name, email, text, website: trap });
  };
  return (
    <form className="xp-form xp-answer" onSubmit={submit} noValidate>
      <div className="sb-grid">
        <div className="sb-field">
          <label htmlFor={`${uid}n`}>{t("xpAnswerName")}</label>
          <input id={`${uid}n`} type="text" maxLength={60} value={name} onChange={(e) => (setName(e.target.value), forget("name"))} required />
          {issue("name") && <p className="sb-error">{issue("name")}</p>}
        </div>
        <div className="sb-field">
          <label htmlFor={`${uid}e`}>{t("xpAnswerEmail")}</label>
          <input id={`${uid}e`} type="email" dir="ltr" maxLength={200} value={email} onChange={(e) => (setEmail(e.target.value), forget("email"))} required />
          {issue("email") && <p className="sb-error">{issue("email")}</p>}
        </div>
      </div>
      <div className="sb-field">
        <label htmlFor={`${uid}t`}>{t("xpAnswerText")}</label>
        <textarea id={`${uid}t`} rows={3} maxLength={REPLY_MAX} value={text} onChange={(e) => (setText(e.target.value), forget("text"))} required />
        {issue("text") && <p className="sb-error">{issue("text")}</p>}
      </div>
      <Trap value={trap} onChange={setTrap} />
      <p className="note">{t("xpAnswerRules")}</p>
      {failed && (
        <p className="sb-error" role="alert">
          {failed}
        </p>
      )}
      <div className="xp-actions">
        <button type="submit" className="btn btn-primary btn-sm" disabled={busy} aria-busy={busy || undefined}>
          {t(busy ? "xpSending" : "xpAnswerSend")}
        </button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
          {t("xpCancel")}
        </button>
      </div>
    </form>
  );
}

/** One mark of the form: five radio buttons drawn as bricks, filled up to the one chosen. */
function MarkField({ name, legend, value, onPick, error }: { name: string; legend: string; value: number | null; onPick: (v: number) => void; error: string | null }) {
  const { t, lang } = useT();
  return (
    <fieldset className="xp-mark">
      <legend>{legend}</legend>
      <span className="xp-mark-bricks">
        {[1, 2, 3, 4, 5].map((i) => (
          <label key={i} data-on={(value !== null && i <= value) || undefined}>
            <input type="radio" name={name} value={i} checked={value === i} onChange={() => onPick(i)} />
            <span className="sr-only">
              {localizeDigits(String(i), lang)}: {t(MARK_WORD[i - 1])}
            </span>
          </label>
        ))}
      </span>
      <span className="xp-mark-word" aria-hidden>
        {value ? t(MARK_WORD[value - 1]) : t("xpMarkHint")}
      </span>
      {error && <p className="sb-error">{error}</p>}
    </fieldset>
  );
}

function WriteForm({ id, name: provider }: { id: string; name: string }) {
  const { t, lang } = useT();
  const uid = useId();
  const { busy, sent, failed, issue, forget, send } = useSend();
  const [name, setName] = useState("");
  const [service, setService] = useState("");
  const [tenure, setTenure] = useState("");
  const [marks, setMarks] = useState<Record<Mark, number | null>>({ stability: null, support: null, billing: null });
  const [text, setText] = useState("");
  const [trap, setTrap] = useState("");
  if (sent)
    return (
      <p className="sb-notice sb-notice-good" role="status">
        {t("xpSent")}
      </p>
    );
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void send("experiences", { provider_id: id, name, service, tenure, ...marks, text, website: trap });
  };
  return (
    <form className="xp-form" onSubmit={submit} noValidate>
      <h3>{fill(t("xpFormTitle"), { name: provider })}</h3>
      <div className="sb-grid">
        <div className="sb-field">
          <label htmlFor={`${uid}n`}>{t("xpName")}</label>
          <input id={`${uid}n`} type="text" maxLength={40} value={name} onChange={(e) => (setName(e.target.value), forget("name"))} required />
          {issue("name") && <p className="sb-error">{issue("name")}</p>}
        </div>
        <div className="sb-field">
          <label htmlFor={`${uid}s`}>{t("xpService")}</label>
          <select id={`${uid}s`} value={service} onChange={(e) => (setService(e.target.value), forget("service"))} required>
            <option value="" disabled>
              {t("xpChoose")}
            </option>
            {(Object.keys(SERVICE_KEY) as Service[]).map((s) => (
              <option key={s} value={s}>
                {t(SERVICE_KEY[s])}
              </option>
            ))}
          </select>
          {issue("service") && <p className="sb-error">{issue("service")}</p>}
        </div>
        <div className="sb-field">
          <label htmlFor={`${uid}d`}>{t("xpTenure")}</label>
          <select id={`${uid}d`} value={tenure} onChange={(e) => (setTenure(e.target.value), forget("tenure"))} required>
            <option value="" disabled>
              {t("xpChoose")}
            </option>
            {(Object.keys(TENURE_KEY) as Tenure[]).map((d) => (
              <option key={d} value={d}>
                {t(TENURE_KEY[d])}
              </option>
            ))}
          </select>
          {issue("tenure") && <p className="sb-error">{issue("tenure")}</p>}
        </div>
      </div>
      <div className="xp-mark-list">
        {MARKS.map((m) => (
          <MarkField key={m} name={`${uid}${m}`} legend={t(MARK_KEY[m])} value={marks[m]} onPick={(v) => (setMarks({ ...marks, [m]: v }), forget(m))} error={issue(m)} />
        ))}
      </div>
      <div className="sb-field">
        <label htmlFor={`${uid}t`}>{t("xpText")}</label>
        <textarea id={`${uid}t`} rows={4} maxLength={TEXT_MAX} value={text} onChange={(e) => (setText(e.target.value), forget("text"))} aria-describedby={`${uid}h`} required />
        <p className="note xp-hint" id={`${uid}h`}>
          <span>{t("xpTextHint")}</span>
          <span>{fill(t("xpLeft"), { n: localizeDigits(String(TEXT_MAX - text.length), lang) })}</span>
        </p>
        {issue("text") && <p className="sb-error">{issue("text")}</p>}
      </div>
      <Trap value={trap} onChange={setTrap} />
      <p className="note">{t("xpRules")}</p>
      {(failed || issue("provider_id")) && (
        <p className="sb-error" role="alert">
          {issue("provider_id") ?? failed}
        </p>
      )}
      <div className="xp-actions">
        <button type="submit" className="btn btn-primary" disabled={busy} aria-busy={busy || undefined}>
          {t(busy ? "xpSending" : "xpSend")}
        </button>
      </div>
    </form>
  );
}

function ProviderPanel({ id, name, data, averageFrom }: { id: string; name: string; data: ProviderExperiences | undefined; averageFrom: number }) {
  const { t, lang } = useT();
  const [all, setAll] = useState(false);
  const n = (v: number | string) => localizeDigits(String(v), lang).replace(".", lang === "fa" ? "٫" : ".");
  const items = data?.items ?? [];
  return (
    <section className="xp-panel" aria-live="polite">
      <h2>
        <ProviderLogo id={id} size={28} />
        {fill(t("xpOf"), { name })}
        {items.length > 0 && <small>{fill(t(items.length === 1 ? "xpCount1" : "xpCount"), { n: n(items.length) })}</small>}
      </h2>
      {data?.average ? (
        <dl className="xp-sum">
          {MARKS.map((m) => (
            <div key={m}>
              <dt>{t(MARK_KEY[m])}</dt>
              <dd>
                {fill(t("xpOutOf"), { x: n(data.average![m]) })}
                <Bricks value={Number(data.average![m])} />
              </dd>
            </div>
          ))}
        </dl>
      ) : (
        items.length > 0 && <p className="note">{fill(t("xpAverageFrom"), { n: n(averageFrom) })}</p>
      )}
      {items.length === 0 ? (
        <p className="xp-none">{fill(t("xpNoneFor"), { name })}</p>
      ) : (
        <ul className="xp-list">
          {(all ? items : items.slice(0, SHOWN_FIRST)).map((e) => (
            <OneExperience key={e.id} e={e} provider={{ id, name }} />
          ))}
        </ul>
      )}
      {!all && items.length > SHOWN_FIRST && (
        <button type="button" className="btn pr-more" onClick={() => setAll(true)}>
          {t("xpMore")}
        </button>
      )}
      {/* keyed by the provider, so a form half filled in for one is never sent about another */}
      <WriteForm key={id} id={id} name={name} />
    </section>
  );
}

export function ExperiencesView({ providers, data, picked, onPick }: { providers: Names; data: ExperiencesFile | null; picked: string | null; onPick: (id: string) => void }) {
  const { t, lang } = useT();
  const name = (id: string) => (lang === "fa" ? providers[id].name_fa || providers[id].name_en : providers[id].name_en);
  const n = (v: number) => localizeDigits(String(v), lang);
  const ids = useMemo(
    () => Object.keys(providers).sort((a, b) => name(a).localeCompare(name(b), lang)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [providers, lang],
  );
  const latest = useMemo(
    () =>
      Object.entries(data?.providers ?? {})
        .filter(([id]) => id in providers)
        .flatMap(([id, p]) => p.items.map((e) => ({ id, e })))
        .sort((a, b) => b.e.written_on.localeCompare(a.e.written_on))
        .slice(0, SHOWN_FIRST),
    [data, providers],
  );
  const chosen = picked && picked in providers ? picked : null;
  return (
    <div className="xp">
      <div className="xp-head">
        <h2>{t("xpTitle")}</h2>
        <p>{t("xpLead")}</p>
      </div>
      <div className="pr-chips xp-pick" role="radiogroup" aria-label={t("xpPick")}>
        {ids.map((id) => {
          const count = data?.providers[id]?.count ?? 0;
          return (
            <label key={id} className="pr-chip">
              <input type="radio" name="xp-provider" checked={chosen === id} onChange={() => onPick(id)} />
              <span>
                <ProviderLogo id={id} size={20} />
                {name(id)}
                {count > 0 && <b className="num">{n(count)}</b>}
              </span>
            </label>
          );
        })}
      </div>
      {chosen ? (
        <ProviderPanel key={chosen} id={chosen} name={name(chosen)} data={data?.providers[chosen]} averageFrom={data?.average_from ?? 3} />
      ) : latest.length > 0 ? (
        <section className="xp-panel">
          <h2>{t("xpLatest")}</h2>
          <p className="note">{t("xpPickHint")}</p>
          <ul className="xp-list">
            {latest.map(({ id, e }) => (
              <OneExperience key={e.id} e={e} provider={{ id, name: name(id) }} showProvider />
            ))}
          </ul>
        </section>
      ) : (
        <p className="xp-none">{t("xpNoneYet")}</p>
      )}
    </div>
  );
}
