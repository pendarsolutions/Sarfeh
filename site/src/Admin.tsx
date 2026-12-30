/**
 * The owner's page (behind the admin password, beside the visit counts at admin/visits/): providers' price
 * submissions, each with its plans and what it would change on the price page, and one button that puts it there
 * (docs/provider-submissions.md).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { ExperiencesAdmin } from "./AdminExperiences";
import { formatWhole, localizeDigits } from "./format";
import { ADMIN, ADMIN_LIVE, ADMIN_LIVE_JSON, ADMIN_VISITS } from "./links";
import { PlanTable, Shell } from "./Shell";
import { useT, type Key } from "./strings";
import {
  STATUSES,
  call,
  decimal,
  errorText,
  fill,
  momentInIran,
  postJson,
  type AdminStatus,
  type ApproveResult,
  type ProviderRead,
  type Detail,
  type RejectResult,
  type Status,
  type Summary,
  type Terms,
} from "./submissions";

const STATUS_KEY: Record<Status, Key> = {
  unverified: "adStatusUnverified",
  pending: "adStatusPending",
  approved: "adStatusApproved",
  rejected: "adStatusRejected",
};
const STATUS_BADGE: Record<Status, string> = {
  unverified: "badge-warn",
  pending: "badge-info",
  approved: "badge-good",
  rejected: "badge-bad",
};
const CPU_KEY: Record<Terms["cpu"], Key> = { shared: "sbCpuShared", dedicated: "sbCpuDedicated", not_stated: "sbCpuNotStated" };
const TRAFFIC_KEY: Record<Terms["traffic_mode"], Key> = {
  unlimited: "sbTrafficUnlimited",
  quota_download: "sbTrafficDownload",
  quota_upload: "sbTrafficUpload",
  quota_total: "sbTrafficTotal",
};
const PROVIDER_ID = /^[a-z0-9]+$/;

/** The address names the open request, so a reload keeps it: /admin/?id=k3v9x2 */
const idFromAddress = () => new URLSearchParams(window.location.search).get("id");
function setAddressId(id: string | null) {
  const params = new URLSearchParams(window.location.search);
  if (id) params.set("id", id);
  else params.delete("id");
  const q = params.toString();
  window.history.replaceState(null, "", q ? `?${q}` : window.location.pathname);
}

function StatusBadge({ status }: { status: Status }) {
  const { t } = useT();
  return <span className={`badge ${STATUS_BADGE[status]}`}>{t(STATUS_KEY[status])}</span>;
}

function TermsList({ terms }: { terms: Terms }) {
  const { t, lang } = useT();
  const money = (s: string) => formatWhole(s, lang);
  return (
    <ul className="ad-terms">
      <li>{fill(t("adTermCpu"), { v: t(CPU_KEY[terms.cpu]) })}</li>
      <li>{fill(t("adTermTraffic"), { v: t(TRAFFIC_KEY[terms.traffic_mode]) })}</li>
      {terms.overage_toman_per_gb && <li>{fill(t("adTermOverage"), { v: money(terms.overage_toman_per_gb) })}</li>}
      <li>{fill(t("adTermIpv4"), { n: localizeDigits(String(terms.ipv4_included), lang) })}</li>
      {terms.ipv4_extra_toman && <li>{fill(t("adTermIpv4Extra"), { v: money(terms.ipv4_extra_toman) })}</li>}
      <li>{fill(t("adTermVat"), { v: t(terms.vat_included ? "sbVatIncluded" : "sbVatExcluded") })}</li>
    </ul>
  );
}

function DiffView({ diff }: { diff: Detail["diff"] }) {
  const { t, lang } = useT();
  if (!diff) return null;
  const n = (v: number) => localizeDigits(String(v), lang);
  const names = (list: string[]) => list.map((x) => `⁨${x}⁩`).join(lang === "fa" ? "، " : ", ");
  return (
    <section className="ad-block" aria-labelledby="ad-diff">
      <h3 id="ad-diff">{t("adDiffTitle")}</h3>
      {diff.read_automatically && (
        <p className="sb-notice sb-notice-warn" role="note">
          {t("adAutoRead")}
        </p>
      )}
      {!diff.exists ? (
        <p>{fill(t("adDiffNewProvider"), { id: diff.provider_id })}</p>
      ) : (
        <ul className="ad-diff">
          {diff.changed.length > 0 && (
            <li>
              <strong>{t("adDiffChanged")}</strong>
              <div className="sb-table-wrap" tabIndex={0} role="region" aria-label={t("adDiffChanged")}>
                <table className="sb-table">
                  <thead>
                    <tr>
                      <th scope="col">{t("sbColName")}</th>
                      <th scope="col">{t("prChColBefore")}</th>
                      <th scope="col">{t("prChColAfter")}</th>
                      <th scope="col">{t("prChColChange")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {diff.changed.map((c) => {
                      const down = c.percent.startsWith("-");
                      return (
                        <tr key={c.name}>
                          <td className="sb-wrap">
                            <bdi>{c.name}</bdi>
                          </td>
                          <td className="num">{formatWhole(c.old_toman, lang)}</td>
                          <td className="num">{formatWhole(c.new_toman, lang)}</td>
                          <td>
                            <span className={`badge ${down ? "badge-good" : "badge-bad"}`}>
                              {fill(t(down ? "prChDown" : "prChUp"), { p: decimal(c.percent.replace("-", ""), lang) })}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </li>
          )}
          {diff.new.length > 0 && <li>{fill(t("adDiffNew"), { n: n(diff.new.length), names: names(diff.new) })}</li>}
          {diff.removed.length > 0 && <li className="ad-removed">{fill(t("adDiffRemoved"), { n: n(diff.removed.length), names: names(diff.removed) })}</li>}
          <li className="note">{fill(t("adDiffUnchanged"), { n: n(diff.unchanged) })}</li>
        </ul>
      )}
    </section>
  );
}

function ResultView({ result }: { result: Detail["result"] }) {
  const { t, lang } = useT();
  if (!result) return null;
  const n = (v: number) => localizeDigits(String(v), lang);
  if (result.status === "rejected") {
    return <p className="sb-notice">{t(result.email_sent ? "adRejectedEmailed" : "adRejectedNotEmailed")}</p>;
  }
  if (result.status !== "approved") return null;
  return (
    <div className="sb-notice sb-notice-good" role="status">
      <p>{fill(t("adApproved"), { n: n(Number(result.plans ?? 0)), id: String(result.provider_id ?? "") })}</p>
      {result.event && (
        <p className="note">
          {fill(t("adEventCounts"), { new: n(result.event.new), changed: n(result.event.changed), removed: n(result.event.removed) })}
        </p>
      )}
      {/* the service's own words about sending the catalog to the price service, shown as they come */}
      {Array.isArray(result.published) && result.published.length > 0 && (
        <ul className="ad-published note" dir="ltr">
          {result.published.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

function DetailView({ id, providers, onDecided, onBack }: { id: string; providers: AdminStatus["providers"]; onDecided: () => void; onBack: () => void }) {
  const { t, lang } = useT();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [providerId, setProviderId] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [noteMissing, setNoteMissing] = useState(false);

  const load = useCallback(
    (pid: string | null) => {
      const q = pid ? `?provider_id=${encodeURIComponent(pid)}` : "";
      return call<Detail>(`admin/submissions/${encodeURIComponent(id)}${q}`).then((r) => {
        if (r.ok) {
          setDetail(r.data);
          setFailed(null);
          setProviderId((cur) => cur ?? r.data.diff?.provider_id ?? r.data.provider_id);
        } else {
          setFailed(r.status === 401 || r.status === 403 ? t("adForbidden") : (errorText(r.body, lang) ?? t("adLoadFailedPlain")));
        }
      });
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [id],
  );

  useEffect(() => {
    setDetail(null);
    setProviderId(null);
    void load(null);
  }, [load]);

  // the diff follows the provider id as it's typed, once it's a valid id and the typing has paused
  const valid = providerId !== null && PROVIDER_ID.test(providerId);
  useEffect(() => {
    if (!detail || !valid || providerId === (detail.diff?.provider_id ?? detail.provider_id)) return;
    const timer = window.setTimeout(() => void load(providerId), 400);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [providerId, valid]);

  if (failed) return <p className="sb-notice sb-notice-bad" role="alert">{failed}</p>;
  if (!detail) return <p role="status">{t("adLoading")}</p>;

  const decided = detail.status === "approved" || detail.status === "rejected";
  const name = (lang === "fa" ? detail.company.name_fa : detail.company.name_en) || detail.company.name_en || detail.company.name_fa;

  async function approve() {
    if (!valid || !providerId) return;
    if (!window.confirm(fill(t("adApproveConfirm"), { name, id: providerId, n: localizeDigits(String(detail!.plans.length), lang) }))) return;
    setBusy("approve");
    setActionError(null);
    const r = await postJson<ApproveResult>(`admin/submissions/${encodeURIComponent(id)}/approve`, { provider_id: providerId });
    setBusy(null);
    if (!r.ok) {
      setActionError(r.status === 0 ? t("sbNetwork") : (errorText(r.body, lang) ?? t("sbServerError")));
      return;
    }
    await load(providerId);
    onDecided();
  }

  async function reject() {
    if (!note.trim()) {
      setNoteMissing(true);
      return;
    }
    setNoteMissing(false);
    setBusy("reject");
    setActionError(null);
    const r = await postJson<RejectResult>(`admin/submissions/${encodeURIComponent(id)}/reject`, { note: note.trim() });
    setBusy(null);
    if (!r.ok) {
      setActionError(r.status === 0 ? t("sbNetwork") : (errorText(r.body, lang) ?? t("sbServerError")));
      return;
    }
    await load(null);
    onDecided();
  }

  return (
    <article className="ad-detail" aria-labelledby="ad-detail-title">
      <p>
        <button type="button" className="btn btn-ghost" onClick={onBack}>
          {t("adBack")}
        </button>
      </p>
      <header className="ad-detail-head">
        <h2 id="ad-detail-title">
          <bdi>{name}</bdi>
        </h2>
        <StatusBadge status={detail.status} />
      </header>
      <ul className="ad-meta note">
        <li>{fill(t("adReceived"), { date: momentInIran(detail.created_at, lang) })}</li>
        {detail.verified_at && <li>{fill(t("adVerifiedAt"), { date: momentInIran(detail.verified_at, lang) })}</li>}
        {detail.decided_at && <li>{fill(t("adDecidedAt"), { date: momentInIran(detail.decided_at, lang) })}</li>}
        {detail.file_name && <li>{fill(t("adFile"), { name: detail.file_name })}</li>}
      </ul>
      {detail.status === "unverified" && <p className="sb-notice sb-notice-warn">{t("adNotVerified")}</p>}

      <div className="ad-columns">
        <section className="ad-block" aria-labelledby="ad-company">
          <h3 id="ad-company">{t("sbCompanyTitle")}</h3>
          <dl className="ad-dl">
            <dt>{t("sbNameFa")}</dt>
            <dd>
              <bdi>{detail.company.name_fa || "—"}</bdi>
            </dd>
            <dt>{t("sbNameEn")}</dt>
            <dd>
              <bdi>{detail.company.name_en || "—"}</bdi>
            </dd>
            <dt>{t("sbWebsite")}</dt>
            <dd>
              {detail.company.website ? (
                <a href={detail.company.website} rel="noopener noreferrer nofollow" dir="ltr">
                  {detail.company.website}
                </a>
              ) : (
                "—"
              )}
            </dd>
          </dl>
        </section>
        <section className="ad-block" aria-labelledby="ad-contact">
          <h3 id="ad-contact">{t("sbContactTitle")}</h3>
          <dl className="ad-dl">
            <dt>{t("sbContactName")}</dt>
            <dd>
              <bdi>{detail.contact.name || "—"}</bdi>
            </dd>
            <dt>{t("sbEmail")}</dt>
            <dd>
              <a href={`mailto:${detail.contact.email}`} dir="ltr">
                {detail.contact.email}
              </a>
            </dd>
            <dt>{t("sbPhone")}</dt>
            <dd dir="ltr">{detail.contact.phone || "—"}</dd>
          </dl>
        </section>
        <section className="ad-block" aria-labelledby="ad-terms">
          <h3 id="ad-terms">{t("sbTermsTitle")}</h3>
          <TermsList terms={detail.terms} />
        </section>
      </div>

      {detail.note && (
        <section className="ad-block" aria-labelledby="ad-note">
          <h3 id="ad-note">{t("adNoteFromProvider")}</h3>
          <p className="pre">
            <bdi>{detail.note}</bdi>
          </p>
        </section>
      )}

      <section className="ad-block" aria-labelledby="ad-plans">
        <h3 id="ad-plans">{fill(t("adPlans"), { n: localizeDigits(String(detail.plans.length), lang) })}</h3>
        <PlanTable plans={detail.plans} caption={fill(t("adPlans"), { n: localizeDigits(String(detail.plans.length), lang) })} />
      </section>

      <DiffView diff={detail.diff} />

      {detail.admin_note && <p className="sb-notice">{fill(t("adAdminNote"), { note: detail.admin_note })}</p>}
      <ResultView result={detail.result} />

      {decided ? (
        <p className="note">{t("adDecided")}</p>
      ) : (
        <section className="ad-block ad-decide" aria-labelledby="ad-decide">
          <h3 id="ad-decide">{t("adDecideTitle")}</h3>
          <div className="sb-field">
            <label htmlFor="provider_id">{t("adProviderId")}</label>
            <input id="provider_id" dir="ltr" list="ad-providers" value={providerId ?? ""} spellCheck={false} autoComplete="off"
              aria-invalid={!valid || undefined} aria-describedby="provider_id-hint"
              onChange={(e) => setProviderId(e.target.value.trim().toLowerCase())} />
            <datalist id="ad-providers">
              {providers.map((p) => (
                <option key={p.id} value={p.id}>
                  {lang === "fa" ? p.name_fa : p.name_en}
                </option>
              ))}
            </datalist>
            <p className={valid ? "note" : "sb-error"} id="provider_id-hint">
              {t(valid ? "adProviderIdHint" : "adProviderIdBad")}
            </p>
          </div>
          <div className="sb-actions">
            <button type="button" className="btn btn-primary" onClick={() => void approve()} disabled={!valid || busy !== null} aria-busy={busy === "approve" || undefined}>
              {busy === "approve" ? t("adApproving") : t("adApprove")}
            </button>
          </div>
          <div className="sb-field">
            <label htmlFor="reject_note">{t("adRejectNote")}</label>
            <textarea id="reject_note" rows={3} value={note} aria-invalid={noteMissing || undefined}
              aria-describedby={noteMissing ? "reject_note-error" : undefined} onChange={(e) => setNote(e.target.value)} />
            {noteMissing && (
              <p className="sb-error" id="reject_note-error" role="alert">
                {t("adNoteRequired")}
              </p>
            )}
          </div>
          <div className="sb-actions">
            <button type="button" className="btn btn-danger" onClick={() => void reject()} disabled={busy !== null} aria-busy={busy === "reject" || undefined}>
              {busy === "reject" ? t("adRejecting") : t("adReject")}
            </button>
          </div>
          {actionError && (
            <p className="sb-notice sb-notice-bad" role="alert">
              {actionError}
            </p>
          )}
        </section>
      )}
    </article>
  );
}

/** The page marks prices read longer ago than this as old (refresh_prices.OLD_AFTER_DAYS). */
const OLD_AFTER_DAYS = 14;

/** Each provider read from its own page: when the prices shown were read, and whether its reads are failing. Server.ir
 *  failed for ten days in December 2026 before anyone saw it; this is where the owner sees it first. */
function ReadsView({ status }: { status: AdminStatus }) {
  const { t, lang } = useT();
  const name = (id: string) => {
    const p = status.providers.find((x) => x.id === id);
    return (p && (lang === "fa" ? p.name_fa : p.name_en)) || id;
  };
  const old = (r: ProviderRead) => !!r.read_on && Date.now() - new Date(r.read_on).getTime() > OLD_AFTER_DAYS * 86400e3;
  const state = (r: ProviderRead) => {
    const n = localizeDigits(String(r.count ?? 0), lang);
    if (r.run === "held") return { cls: "sb-notice-warn", text: fill(t("adReadsHeld"), { n }) };
    if (r.run === "failed" && !r.last_ok) return { cls: "", text: t("adReadsManual") };
    if (r.run === "failed")
      return { cls: "sb-notice-bad", text: fill(t("adReadsFailing"), { n, since: momentInIran(r.since ?? "", lang) }) };
    return { cls: "", text: t("adReadsOk") };
  };
  // the failing ones first, then the held, then the rest by name
  const rank = (r: ProviderRead) => (r.run === "failed" && r.last_ok ? 0 : r.run === "held" ? 1 : 2);
  const rows = [...status.reads].sort((a, b) => rank(a) - rank(b) || name(a.id).localeCompare(name(b.id)));
  return (
    <section className="ad-reads" aria-label={t("adReadsTitle")}>
      <h2>{t("adReadsTitle")}</h2>
      {!status.owner_alerts_configured && (
        <p className="sb-notice sb-notice-warn" role="note">
          {t("adReadsAlertsOff")}
        </p>
      )}
      <div className="sb-table-wrap" tabIndex={0} role="region" aria-label={t("adReadsTitle")}>
        <table className="sb-table">
          <thead>
            <tr>
              <th scope="col">{t("adReadsProvider")}</th>
              <th scope="col">{t("adReadsOnPage")}</th>
              <th scope="col">{t("adReadsState")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const s = state(r);
              return (
                <tr key={r.id}>
                  <th scope="row">
                    <bdi>{name(r.id)}</bdi>
                  </th>
                  <td>
                    {r.read_on ? momentInIran(r.read_on, lang) : "—"}
                    {old(r) && <> <span className="badge badge-warn">{t("adReadsOld")}</span></>}
                  </td>
                  <td className={s.cls ? `sb-notice ${s.cls}` : undefined}>
                    {s.text}
                    {r.run && r.last_ok && r.last_error && (
                      <>
                        <br />
                        <bdi dir="ltr" className="note">
                          {r.last_error}
                        </bdi>
                      </>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function Admin() {
  const { t, lang } = useT();
  const [status, setStatus] = useState<AdminStatus | null>(null);
  const [list, setList] = useState<Summary[] | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [filter, setFilter] = useState<Status | null>(null);
  const [open, setOpen] = useState<string | null>(idFromAddress);

  const refresh = useCallback(() => {
    void call<AdminStatus>("admin/status").then((r) => r.ok && setStatus(r.data));
    void call<{ submissions: Summary[] }>("admin/submissions").then((r) => {
      if (r.ok) {
        setList(r.data.submissions);
        setFailed(null);
      } else {
        setFailed(
          r.status === 401 || r.status === 403
            ? t("adForbidden")
            : r.status === 0
              ? t("sbNetwork")
              : fill(t("adLoadFailed"), { msg: errorText(r.body, lang) ?? String(r.status) }),
        );
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(refresh, [refresh]);
  // how many are on the site, beside the link to who they are: read again every half minute while the page is shown
  const [here, setHere] = useState<number | null>(null);
  useEffect(() => {
    const read = () => {
      if (document.hidden) return;
      fetch(ADMIN_LIVE_JSON, { cache: "no-store" })
        .then((r) => (r.ok ? (r.json() as Promise<{ here: number }>) : null))
        .then((d) => setHere(d && typeof d.here === "number" ? d.here : null))
        .catch(() => setHere(null));
    };
    read();
    const id = window.setInterval(read, 30000);
    return () => window.clearInterval(id);
  }, []);

  const show = (id: string | null) => {
    setOpen(id);
    setAddressId(id);
    window.scrollTo({ top: 0 });
  };
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const s of list ?? []) c[s.status] = (c[s.status] ?? 0) + 1;
    return c;
  }, [list]);
  const shown = (list ?? []).filter((s) => filter === null || s.status === filter);
  const n = (v: number) => localizeDigits(String(v), lang);

  return (
    <Shell>
      <nav className="ad-nav" aria-label={t("adNavLabel")}>
        <a href={ADMIN} aria-current="page">
          {t("adNavSubmissions")}
        </a>
        <a href={ADMIN_VISITS}>{t("adNavVisits")}</a>
        <a href={ADMIN_LIVE}>
          {t("adNavLive")}
          {here !== null && (
            <span className={`badge${here > 0 ? " badge-good" : ""}`} title={fill(t("adNavLiveCount"), { n: n(here) })}>
              {n(here)}
            </span>
          )}
        </a>
      </nav>
      <div className="pr-head">
        <h1>{t("adTitle")}</h1>
      </div>
      {status && !status.email_configured && (
        <p className="sb-notice sb-notice-warn" role="note">
          {t("adEmailOff")}
        </p>
      )}

      {!open && status && <ExperiencesAdmin providers={status.providers} />}

      {!open && status?.reads && <ReadsView status={status} />}

      {open ? (
        <DetailView id={open} providers={status?.providers ?? []} onDecided={refresh} onBack={() => show(null)} />
      ) : failed ? (
        <p className="sb-notice sb-notice-bad" role="alert">
          {failed}
        </p>
      ) : !list ? (
        <p role="status">{t("adLoading")}</p>
      ) : (
        <section className="ad-list" aria-label={t("adTitle")}>
          <div className="pr-chips" role="radiogroup" aria-label={t("adFilter")}>
            {[null, ...STATUSES].map((s) => (
              <label key={s ?? "all"} className="pr-chip">
                <input type="radio" name="status" checked={filter === s} onChange={() => setFilter(s)} />
                <span>
                  {s === null ? t("adFilterAll") : t(STATUS_KEY[s])} {n(s === null ? list.length : (counts[s] ?? 0))}
                </span>
              </label>
            ))}
          </div>
          {shown.length === 0 ? (
            <p className="note">{t("adEmpty")}</p>
          ) : (
            <ul className="ad-items">
              {shown.map((s) => (
                <li key={s.id}>
                  <button type="button" className="ad-item" onClick={() => show(s.id)}>
                    <span className="ad-item-head">
                      <strong>
                        <bdi>{(lang === "fa" ? s.company.name_fa : s.company.name_en) || s.company.name_en || s.company.name_fa}</bdi>
                      </strong>
                      <StatusBadge status={s.status} />
                    </span>
                    <span className="note">
                      {fill(t("adPlans"), { n: n(s.plans_count) })} ·{" "}
                      {s.provider_exists ? fill(t("adExisting"), { id: s.provider_id }) : fill(t("adNewProvider"), { id: s.provider_id })} ·{" "}
                      <bdi dir="ltr">{s.contact.email}</bdi>
                    </span>
                    <span className="note">{fill(t("adReceived"), { date: momentInIran(s.created_at, lang) })}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </Shell>
  );
}
