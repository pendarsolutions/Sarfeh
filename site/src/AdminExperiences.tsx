/**
 * The owner's reading of customers' experiences (docs/customer-experiences.md), on the admin page above the price
 * submissions: what waits, what the filter found in it, and the buttons that put it on the price page, turn it down
 * or take it off again. A provider's answer waits here too, with whether its email is at the provider's own domain.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Bricks, MARKS, MARK_KEY, SERVICE_KEY, TENURE_KEY, type Experience } from "./Experiences";
import { localizeDigits } from "./format";
import { useT, type Key } from "./strings";
import { call, errorText, fill, momentInIran, postJson, type AdminStatus } from "./submissions";

type XStatus = "pending" | "approved" | "rejected" | "removed";
type Flag = "word" | "accusation" | "link" | "contact";
interface Waiting {
  name: string;
  email: string;
  text: string;
  sent_at: string;
  email_at_website: boolean;
  flags: Flag[];
}
interface Row extends Omit<Experience, "reply" | "written_on"> {
  status: XStatus;
  provider_id: string;
  created_at: string;
  flags: Flag[];
  /** how many other experiences came from the same address */
  same_address: number;
  reply: string | null;
  reply_waiting: Waiting | null;
}

const STATUSES: XStatus[] = ["pending", "approved", "rejected", "removed"];
const STATUS_KEY: Record<XStatus, Key> = { pending: "axStatusPending", approved: "axStatusApproved", rejected: "axStatusRejected", removed: "axStatusRemoved" };
const STATUS_BADGE: Record<XStatus, string> = { pending: "badge-info", approved: "badge-good", rejected: "badge-bad", removed: "" };
const FLAG_KEY: Record<Flag, Key> = { word: "axFlagWord", accusation: "axFlagAccusation", link: "axFlagLink", contact: "axFlagContact" };

function Flags({ flags }: { flags: Flag[] }) {
  const { t } = useT();
  return (
    <>
      {flags.map((f) => (
        <span key={f} className="badge badge-bad">
          {t(FLAG_KEY[f] ?? "axFlagWord")}
        </span>
      ))}
    </>
  );
}

function Item({ row, provider, marked, onChanged }: { row: Row; provider: string; marked: boolean; onChanged: () => void }) {
  const { t, lang } = useT();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [reply, setReply] = useState(row.reply ?? "");
  const ref = useRef<HTMLLIElement>(null);
  // the one a Telegram message pointed at comes into view
  useEffect(() => {
    if (marked) ref.current?.scrollIntoView({ block: "center" });
  }, [marked]);
  const n = (v: number) => localizeDigits(String(v), lang);

  const act = async (path: string, init?: { method: "PUT"; data: unknown }) => {
    setBusy(true);
    setFailed(null);
    const r = init
      ? await call(path, { method: init.method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(init.data) })
      : await postJson(path, {});
    setBusy(false);
    if (r.ok) onChanged();
    else setFailed(fill(t("axFailed"), { msg: r.status === 0 ? t("sbNetwork") : (errorText(r.body, lang) ?? String(r.status)) }));
  };
  const decide = (decision: string) => void act(`admin/experiences/${row.id}/${decision}`);

  return (
    <li className="ax-item" ref={ref} data-marked={marked || undefined}>
      <div className="ax-head">
        <strong>{provider}</strong>
        <span className={`badge ${STATUS_BADGE[row.status]}`}>{t(STATUS_KEY[row.status])}</span>
        <Flags flags={row.flags} />
        {row.same_address > 0 && <span className="badge badge-warn">{fill(t("axSameAddress"), { n: n(row.same_address) })}</span>}
      </div>
      <p className="note">
        <bdi>{row.name}</bdi>، {t(SERVICE_KEY[row.service] ?? "xpServiceOther")}، {t(TENURE_KEY[row.tenure] ?? "xpTenureShort")}، {momentInIran(row.created_at, lang)}
      </p>
      <p className="xp-text" dir="auto">
        {row.text}
      </p>
      <p className="xp-marks">
        {MARKS.map((m) => (
          <span key={m}>
            {t(MARK_KEY[m])} <Bricks value={row[m]} label={fill(t("xpOutOf"), { x: n(row[m]) })} />
          </span>
        ))}
      </p>

      {row.reply_waiting && (
        <div className="ax-waiting">
          <div className="ax-head">
            <strong>{t("axWaitingReply")}</strong>
            <span className={`badge ${row.reply_waiting.email_at_website ? "badge-good" : "badge-warn"}`}>
              {t(row.reply_waiting.email_at_website ? "axEmailAtSite" : "axEmailElsewhere")}
            </span>
            <Flags flags={row.reply_waiting.flags} />
          </div>
          <p className="note">
            <bdi>{row.reply_waiting.name}</bdi>، <bdi dir="ltr">{row.reply_waiting.email}</bdi>، {momentInIran(row.reply_waiting.sent_at, lang)}
          </p>
          <p className="xp-text" dir="auto">
            {row.reply_waiting.text}
          </p>
          <div className="xp-actions">
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => decide("reply/publish")}>
              {t("axReplyPublish")}
            </button>
            <button type="button" className="btn btn-sm" disabled={busy} onClick={() => decide("reply/discard")}>
              {t("axReplyDiscard")}
            </button>
          </div>
        </div>
      )}

      {row.status === "approved" && (
        <div className="sb-field">
          <label htmlFor={`ax-${row.id}`}>{t("axReply")}</label>
          <textarea id={`ax-${row.id}`} rows={2} maxLength={600} value={reply} placeholder={t("axReplyPlaceholder")} onChange={(e) => setReply(e.target.value)} />
        </div>
      )}
      {failed && (
        <p className="sb-error" role="alert">
          {failed}
        </p>
      )}
      <div className="xp-actions">
        {(row.status === "pending" || row.status === "rejected") && (
          <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => decide("approve")}>
            {t("axApprove")}
          </button>
        )}
        {row.status === "pending" && (
          <button type="button" className="btn btn-sm" disabled={busy} onClick={() => decide("reject")}>
            {t("axReject")}
          </button>
        )}
        {row.status === "approved" && (
          <>
            <button
              type="button"
              className="btn btn-sm"
              disabled={busy || reply.trim() === (row.reply ?? "")}
              onClick={() => void act(`admin/experiences/${row.id}/reply`, { method: "PUT", data: { text: reply } })}
            >
              {t("axReplySave")}
            </button>
            <button type="button" className="btn btn-danger btn-sm" disabled={busy} onClick={() => decide("remove")}>
              {t("axRemove")}
            </button>
          </>
        )}
      </div>
    </li>
  );
}

export function ExperiencesAdmin({ providers }: { providers: AdminStatus["providers"] }) {
  const { t, lang } = useT();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [filter, setFilter] = useState<XStatus | null>("pending");
  const marked = new URLSearchParams(window.location.search).get("experience");
  const refresh = useCallback(() => {
    void call<{ experiences: Row[] }>("admin/experiences").then((r) => r.ok && setRows(r.data.experiences));
  }, []);
  useEffect(refresh, [refresh]);
  // a message's link opens its experience whatever its state now is
  useEffect(() => {
    const row = rows?.find((r) => r.id === marked);
    if (row && row.status !== "pending") setFilter(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows === null]);
  if (!rows) return null;

  const n = (v: number) => localizeDigits(String(v), lang);
  const waiting = (r: Row) => r.status === "pending" || r.reply_waiting !== null;
  const shown = rows.filter((r) => (filter === null ? true : filter === "pending" ? waiting(r) : r.status === filter));
  const count = (s: XStatus | null) => (s === null ? rows.length : s === "pending" ? rows.filter(waiting).length : rows.filter((r) => r.status === s).length);
  const name = (id: string) => {
    const p = providers.find((x) => x.id === id);
    return p ? (lang === "fa" ? p.name_fa : p.name_en) : id;
  };
  return (
    <section className="ad-list ax" aria-label={t("axTitle")}>
      <h2>{t("axTitle")}</h2>
      <div className="pr-chips" role="radiogroup" aria-label={t("adFilter")}>
        {[null, ...STATUSES].map((s) => (
          <label key={s ?? "all"} className="pr-chip">
            <input type="radio" name="ax-status" checked={filter === s} onChange={() => setFilter(s)} />
            <span>
              {s === null ? t("adFilterAll") : t(STATUS_KEY[s])} {n(count(s))}
            </span>
          </label>
        ))}
      </div>
      {shown.length === 0 ? (
        <p className="note">{t("axEmpty")}</p>
      ) : (
        <ul className="ad-items">
          {shown.map((r) => (
            <Item key={`${r.id}-${r.status}-${r.reply ?? ""}-${r.reply_waiting?.sent_at ?? ""}`} row={r} provider={name(r.provider_id)} marked={r.id === marked} onChanged={refresh} />
          ))}
        </ul>
      )}
    </section>
  );
}
