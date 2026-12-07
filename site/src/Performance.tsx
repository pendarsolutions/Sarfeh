/**
 * The performance page: what Pendar's server tests measured, from public/performance.json
 * (scripts/build_performance_page.py). Every figure arrives worked out, as on the price page; this only shows it.
 * The rules for testing and publishing are in docs/performance-policy.md.
 */
import { useEffect, useState } from "react";
import { Shell } from "./Shell";
import { localizeDigits } from "./format";
import { ProviderLogo } from "./Logo";
import type { Lang } from "./lang";
import { PERFORMANCE_JSON, PERFORMANCE_POLICY, PRICES } from "./links";
import { at, useReveal } from "./motion";
import { useT, type Key } from "./strings";

interface Figure {
  group: string;
  name_fa: string;
  name_en: string;
  unit_fa: string;
  unit_en: string;
  /** null when the place never answered (no_answer) */
  median: number | null;
  bad_end: number | null;
  runs: number;
  more_is_better: boolean;
  no_answer?: boolean;
}
interface Server {
  label: string;
  provider_id: string;
  name_fa: string;
  name_en: string;
  cpus: number;
  memory_gb: number;
  how_fa: string;
  how_en: string;
  first: string;
  last: string;
  runs: number;
  groups: string[];
  figures: Figure[];
}
interface Data {
  generated_at: string;
  servers: Server[];
}

const GROUPS: [string, Key][] = [
  ["steal", "pfGroupSteal"],
  ["cpu", "pfGroupCpu"],
  ["memory", "pfGroupMemory"],
  ["disk", "pfGroupDisk"],
  ["latency_iran", "pfGroupLatencyIran"],
  ["latency_outside", "pfGroupLatencyOutside"],
  ["download", "pfGroupDownload"],
];

/** A measured figure for reading: two decimals under 10, one under 100, whole above; Persian digits in Persian. */
function num(v: number, lang: Lang): string {
  const digits = v < 10 ? 2 : v < 100 ? 1 : 0;
  const s = v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return lang === "fa" ? localizeDigits(s.replace(/,/g, "٬").replace(".", "٫"), lang) : s;
}

function day(iso: string, lang: Lang): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(lang === "fa" ? "fa-IR-u-ca-persian" : "en-GB", {
    day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Tehran",
  }).format(d);
}

const WEEK_MS = 7 * 24 * 3600 * 1000;

/** When a server's first week of testing ends, if it hasn't yet (as of the data's date); else null. */
function firstWeekEnds(s: Server, generatedAt: string): string | null {
  const first = Date.parse(s.first);
  const now = Date.parse(generatedAt);
  if (Number.isNaN(first) || Number.isNaN(now) || now - first >= WEEK_MS) return null;
  return new Date(first + WEEK_MS).toISOString();
}

const fill = (s: string, vars: Record<string, string>) => s.replace(/\{(\w+)\}/g, (_, k: string) => vars[k] ?? "");

function Results({ data }: { data: Data }) {
  const { t, lang } = useT();
  const fa = lang === "fa";
  const servers = data.servers;
  // here, not in the page: the tables are only on the page once the figures have arrived
  useReveal();
  return (
    <>
      <section className="pf-servers">
        {servers.map((s, i) => (
          <article key={s.label} className="pf-server" style={at(i)}>
            <h2 className="pf-server-name">
              <ProviderLogo id={s.provider_id} size={28} />
              {fa ? s.name_fa : s.name_en}
            </h2>
            <p className="note">
              {/* not a middle dot in Persian: beside Persian digits it reads as a zero (۰), "· ۲ اجرا" as "۲۰ اجرا" */}
              {fill(t("pfSize"), { cpus: localizeDigits(String(s.cpus), lang), memory: localizeDigits(String(s.memory_gb), lang) })}
              {fa ? "؛ " : " · "}
              {fill(t("pfRuns"), { runs: localizeDigits(String(s.runs), lang), first: day(s.first, lang), last: day(s.last, lang) })}
            </p>
            {firstWeekEnds(s, data.generated_at) && (
              <p className="note">
                <strong>{fill(t("pfFirstWeek"), { date: day(firstWeekEnds(s, data.generated_at)!, lang) })}</strong>
              </p>
            )}
            <p>{fa ? s.how_fa : s.how_en}</p>
          </article>
        ))}
      </section>

      {GROUPS.map(([group, title]) => {
        const rows = new Map<string, (Figure | undefined)[]>();
        servers.forEach((s, i) =>
          s.figures
            .filter((f) => f.group === group)
            .forEach((f) => {
              const key = f.name_en;
              // filled, not a sparse Array(n): map() skips holes, and a server without the figure would lose its cell
              if (!rows.has(key)) rows.set(key, Array.from({ length: servers.length }, () => undefined));
              rows.get(key)![i] = f;
            }),
        );
        const any = servers.some((s) => s.groups.includes(group));
        return (
          <section key={group} className="pf-group" data-reveal>
            <h2 className="reveal" style={at(0)}>
              {t(title)}
            </h2>
            {!any ? (
              <p className="muted reveal" style={at(1)}>
                {t(group === "cpu" || group === "disk" ? "pfNotYetLoad" : "pfNotYet")}
              </p>
            ) : (
              <div className="sb-table-wrap reveal" style={at(1)} tabIndex={0} role="region" aria-label={t(title)}>
                <table className="sb-table pf-table">
                  <thead>
                    <tr>
                      <th scope="col">{t("pfColWhat")}</th>
                      {servers.map((s) => (
                        <th scope="col" key={s.label}>
                          {fa ? s.name_fa : s.name_en}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {[...rows.entries()].map(([key, cells], r) => {
                      const first = cells.find(Boolean)!;
                      return (
                        <tr key={key} style={at(r)}>
                          <th scope="row">
                            <bdi>{fa ? first.name_fa : first.name_en}</bdi> <span className="note">({fa ? first.unit_fa : first.unit_en})</span>
                          </th>
                          {cells.map((f, i) => (
                            <td key={i}>
                              {!f ? (
                                "—"
                              ) : f.median === null || f.bad_end === null ? (
                                <span className="muted">{t("pfNoAnswer")}</span>
                              ) : (
                                <>
                                  <strong>{num(f.median, lang)}</strong>
                                  <span className="note pf-bad">{fill(t("pfBadEnd"), { v: num(f.bad_end, lang) })}</span>
                                </>
                              )}
                            </td>
                          ))}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <p className="note reveal" style={at(2)}>
              {t(`${title}Why` as Key)}
            </p>
          </section>
        );
      })}
    </>
  );
}

export function Performance() {
  const { t, lang } = useT();
  const [data, setData] = useState<Data | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    fetch(PERFORMANCE_JSON, { cache: "no-cache" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d: Data) => live && setData(d))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, []);

  return (
    <Shell current="performance">
      <div className="pr-head">
        <h1>{t("pfTitle")}</h1>
        <p>{t("pfLead")}</p>
        {data && <p className="note">{fill(t("pfUpdated"), { date: day(data.generated_at, lang) })}</p>}
      </div>
      <div className="alert-box pf-early" role="note">
        <strong>{t("pfEarlyTitle")}</strong> {t("pfEarly")}
      </div>
      {data ? <Results data={data} /> : <p role="status">{t(failed ? "pfError" : "pfLoading")}</p>}
      <section className="pr-method" data-reveal>
        <h2 className="reveal" style={at(0)}>
          {t("pfHowTitle")}
        </h2>
        <ul className="reveal" style={at(1)}>
          {(["pfHow1", "pfHow2", "pfHow3", "pfHow4"] as Key[]).map((k) => (
            <li key={k}>{t(k)}</li>
          ))}
        </ul>
        <ul className="pr-links reveal" style={at(2)}>
          <li>
            <a href={PERFORMANCE_POLICY(lang)}>{t("pfPolicy")}</a>
          </li>
          <li>
            <a href={PERFORMANCE_JSON} download>
              {t("pfData")}
            </a>
          </li>
          <li>
            <a href={PRICES}>{t("pfToPrices")}</a>
          </li>
        </ul>
      </section>
    </Shell>
  );
}
