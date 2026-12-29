/**
 * The performance page: what Pendar's server tests measured, from public/performance.json
 * (scripts/build_performance_page.py). Every figure arrives worked out, as on the price page; this only shows it.
 * The rules for testing and publishing are in docs/performance-policy.md.
 *
 * The tests come first, a line each: the ones still running, then the finished ones, whose dates and figures no longer
 * change and which link to their report (src/report-list.ts). How a server was obtained opens under its line.
 *
 * Each measure is drawn on its own: a bar per server, in the same order on every one, so a provider is found in the
 * same place all down the page; the order is the data's, never the result's (the results are not a ranking). A table
 * of the same figures is one switch away, and the servers shown can be narrowed to the ones being weighed.
 */
import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { Shell } from "./Shell";
import { localizeDigits } from "./format";
import { ProviderLogo } from "./Logo";
import type { Lang } from "./lang";
import { PERFORMANCE_JSON, PERFORMANCE_POLICY, PRICES, REPORTS, report } from "./links";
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
/** A service a deployment needs: in what share of the checks it worked, and what usually happened. */
interface Site {
  name_fa: string;
  name_en: string;
  checks: number;
  ok_percent: number;
  usual: "ok" | "refused" | "filtered" | "no_answer" | "error";
  through_proxy: boolean;
  /** the time of a small request when it worked, in ms; null when it never did */
  median: number | null;
  bad_end: number | null;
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
  sites?: Site[];
  /** the test has ended: `last` is its last run for good (deploy/sarfeh-site/performance-servers.json) */
  finished?: boolean;
  /** who paid for the server: Pendar, or the provider with a credit */
  paid_by?: "pendar" | "provider";
  /** the server also ran other work during the test */
  in_use?: boolean;
  /** its report at pendarsolutions.ir/reports/<report>/ */
  report?: string;
}
interface Data {
  generated_at: string;
  servers: Server[];
}

/** [group, its heading, its short name in the section links] */
const GROUPS: [string, Key, Key][] = [
  ["steal", "pfGroupSteal", "pfJumpSteal"],
  ["cpu", "pfGroupCpu", "pfJumpCpu"],
  ["memory", "pfGroupMemory", "pfJumpMemory"],
  ["crypto", "pfGroupCrypto", "pfJumpCrypto"],
  ["disk", "pfGroupDisk", "pfJumpDisk"],
  ["latency_iran", "pfGroupLatencyIran", "pfJumpLatencyIran"],
  ["latency_outside", "pfGroupLatencyOutside", "pfJumpLatencyOutside"],
  ["dns", "pfGroupDns", "pfJumpDns"],
  ["sites", "pfGroupSites", "pfJumpSites"],
  ["download", "pfGroupDownload", "pfJumpDownload"],
  ["upload", "pfGroupUpload", "pfJumpUpload"],
];
/** the tests that keep a server busy: not run on servers in use */
const LOAD_GROUPS = new Set(["cpu", "crypto", "disk"]);

const SITE_WORDS: Record<Site["usual"], Key> = {
  ok: "pfSiteOk",
  refused: "pfSiteRefused",
  filtered: "pfSiteFiltered",
  no_answer: "pfNoAnswer",
  error: "pfSiteError",
};
const SITE_SHORT: Record<Site["usual"], Key> = {
  ok: "pfSiteOk",
  refused: "pfSiteRefusedShort",
  filtered: "pfSiteFilteredShort",
  no_answer: "pfNoAnswerShort",
  error: "pfSiteErrorShort",
};
/** a mark for each outcome, so the grid never says it by colour alone */
const SITE_MARK: Record<Site["usual"], string> = { ok: "✓", refused: "✕", filtered: "⊘", no_answer: "…", error: "!" };
const SITE_TONE: Record<Site["usual"], string> = { ok: "ok", refused: "warn", filtered: "bad", no_answer: "bad", error: "bad" };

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

/** A day without its year and hour, for a line of the test list: ۲۳ آذر, or 14 December. */
function shortDay(iso: string, lang: Lang): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(lang === "fa" ? "fa-IR-u-ca-persian" : "en-GB", { day: "numeric", month: "long", timeZone: "Asia/Tehran" }).format(d);
}

/** A count for reading: 2,097, or ۲٬۰۹۷. */
function count(v: number, lang: Lang): string {
  const s = v.toLocaleString("en-US");
  return lang === "fa" ? localizeDigits(s.replace(/,/g, "٬"), lang) : s;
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

type View = "chart" | "table";

/** What the address asks for: `?servers=a,b` (labels; all when absent or none known) and `?view=table`. */
function fromAddress(labels: string[]): { picked: string[]; view: View } {
  const q = new URLSearchParams(location.search);
  const want = new Set((q.get("servers") ?? "").split(",").filter(Boolean));
  const picked = labels.filter((l) => want.has(l));
  return { picked: picked.length ? picked : labels, view: q.get("view") === "table" ? "table" : "chart" };
}

/** Keeps the address in step, so a comparison can be shared as a link; the section anchor stays. */
function toAddress(picked: string[], all: number, view: View): void {
  const q = new URLSearchParams(location.search);
  q.delete("servers");
  q.delete("view");
  // labels are plain (letters, digits, hyphens), so the commas are written as commas, readable in a shared link
  const own = [picked.length < all ? `servers=${picked.map(encodeURIComponent).join(",")}` : "", view === "table" ? "view=table" : ""];
  const search = [q.toString(), ...own].filter(Boolean).join("&");
  history.replaceState(history.state, "", `${location.pathname}${search ? `?${search}` : ""}${location.hash}`);
}

/** One measure across the servers shown: a cell per server, undefined where that server didn't measure it. */
interface Measure {
  key: string;
  first: Figure;
  cells: (Figure | undefined)[];
}

function measuresOf(group: string, servers: Server[]): Measure[] {
  const rows = new Map<string, Measure>();
  servers.forEach((s, i) =>
    s.figures
      .filter((f) => f.group === group)
      .forEach((f) => {
        // filled, not a sparse Array(n): map() skips holes, and a server without the figure would lose its cell
        if (!rows.has(f.name_en)) rows.set(f.name_en, { key: f.name_en, first: f, cells: Array.from({ length: servers.length }, () => undefined) });
        rows.get(f.name_en)!.cells[i] = f;
      }),
  );
  return [...rows.values()];
}

function sitesOf(servers: Server[]): [string, (Site | undefined)[]][] {
  const rows = new Map<string, (Site | undefined)[]>();
  servers.forEach((s, i) =>
    (s.sites ?? []).forEach((v) => {
      if (!rows.has(v.name_en)) rows.set(v.name_en, Array.from({ length: servers.length }, () => undefined));
      rows.get(v.name_en)![i] = v;
    }),
  );
  return [...rows.entries()];
}

/** The exact figures of the row under the pointer (or the one tapped), beside it. */
interface Tip {
  x: number;
  y: number;
  title: string;
  lines: string[];
  row: string;
  pinned: boolean;
}

/** One service on one server, in the table: what usually happened, the time when it worked, and how it was reached. */
function SiteCell({ v }: { v: Site }) {
  const { t, lang } = useT();
  return (
    <>
      <strong className={v.usual === "ok" ? "pf-ok" : "pf-no"}>{t(SITE_WORDS[v.usual] ?? "pfSiteError")}</strong>
      {v.usual === "ok" && v.median !== null && (
        <span className="note pf-bad">{fill(t("pfSiteTime"), { v: num(v.median, lang) })}</span>
      )}
      {v.ok_percent > 0 && v.ok_percent < 100 && (
        <span className="note pf-bad">{fill(t("pfSiteShare"), { v: localizeDigits(String(Math.round(v.ok_percent)), lang) })}</span>
      )}
      {v.through_proxy && <span className="note pf-bad">{t("pfSiteProxy")}</span>}
    </>
  );
}

/** One service on one server, in the grid: a mark and a word or the time, the share when not every check worked. */
function SiteMark({ v }: { v: Site }) {
  const { t, lang } = useT();
  const sep = lang === "fa" ? "، " : ", ";
  const share = Math.round(v.ok_percent);
  const partial = share > 0 && share < 100;
  const usual = SITE_MARK[v.usual] ? v.usual : "error";
  return (
    <span className={`pf-s pf-s-${SITE_TONE[usual]}`}>
      <span className="pf-s-main">
        <span className="pf-s-mark" aria-hidden>
          {SITE_MARK[usual]}
        </span>
        {usual === "ok" && v.median !== null ? <bdi>{num(v.median, lang)}</bdi> : t(SITE_SHORT[usual])}
      </span>
      {(partial || v.through_proxy) && (
        <span className="pf-s-sub">
          {[partial ? fill(t("pfSitePct"), { v: localizeDigits(String(share), lang) }) : "", v.through_proxy ? t("pfSiteProxyShort") : ""]
            .filter(Boolean)
            .join(sep)}
        </span>
      )}
      <span className="sr-only">
        {t(SITE_WORDS[usual])}
        {usual === "ok" && v.median !== null ? `${sep}${fill(t("pfSiteTime"), { v: num(v.median, lang) })}` : ""}
        {partial ? `${sep}${fill(t("pfSiteShare"), { v: localizeDigits(String(share), lang) })}` : ""}
        {v.through_proxy ? `${sep}${t("pfSiteProxy")}` : ""}
      </span>
    </span>
  );
}

/** The column heads of a grid or table: each server's logo over its name. */
function ServerHead({ s }: { s: Server }) {
  const { lang } = useT();
  return (
    <th scope="col">
      <span className="pf-col">
        <ProviderLogo id={s.provider_id} size={22} />
        <span>{lang === "fa" ? s.name_fa : s.name_en}</span>
      </span>
    </th>
  );
}

/** A measure drawn: a bar per server from zero to its typical value, a thin mark at the bad end of its week. */
function MeasureChart({
  m,
  servers,
  index,
  tip,
  onTip,
}: {
  m: Measure;
  servers: Server[];
  index: number;
  tip: Tip | null;
  onTip: (t: Tip | null) => void;
}) {
  const { t, lang } = useT();
  const fa = lang === "fa";
  const unit = fa ? m.first.unit_fa : m.first.unit_en;
  // a share is drawn out of a hundred, so 0.6% of the CPU taken looks as small as it is; anything else, out of the
  // largest figure shown (typical or bad end), so every bar and mark fits
  const top =
    m.first.unit_en === "%"
      ? 100
      : Math.max(0, ...m.cells.flatMap((f) => (f && f.median !== null ? [f.median, f.bad_end ?? 0] : []))) || 1;
  const pos = (v: number) => `${Math.min(100, Math.max(0, (v / top) * 100))}%`;
  return (
    <figure className="pf-measure">
      <figcaption>
        <span className="pf-m-name">
          <bdi>{fa ? m.first.name_fa : m.first.name_en}</bdi>
        </span>
        <span className="pf-m-meta">
          <bdi>{unit}</bdi>
          <span className="pf-dir">
            <span aria-hidden>{m.first.more_is_better ? "↑" : "↓"}</span> {t(m.first.more_is_better ? "pfMore" : "pfLess")}
          </span>
        </span>
      </figcaption>
      <ul className="pf-rows">
        {m.cells.map((f, i) => {
          const s = servers[i];
          const name = fa ? s.name_fa : s.name_en;
          const id = `${m.key}|${s.label}`;
          const measured = f && f.median !== null && f.bad_end !== null;
          const lines = measured
            ? [
                `${t("pfKeyUsual")}: ${num(f.median!, lang)} ${unit}`,
                `${t("pfKeyBad")}: ${num(f.bad_end!, lang)} ${unit}`,
                fill(t("pfTipRuns"), { runs: localizeDigits(String(f.runs), lang) }),
              ]
            : [];
          const show = (e: { clientX: number; clientY: number }, pinned: boolean) =>
            onTip({ x: e.clientX, y: e.clientY, title: name, lines, row: id, pinned });
          return (
            <li
              key={s.label}
              className={`pf-row${tip?.row === id ? " is-tipped" : ""}`}
              style={at(Math.min(index + i, 12))}
              onPointerMove={measured ? (e) => e.pointerType === "mouse" && !tip?.pinned && show(e, false) : undefined}
              onPointerLeave={measured ? (e) => e.pointerType === "mouse" && !tip?.pinned && onTip(null) : undefined}
              onClick={measured ? (e) => (tip?.row === id && tip.pinned ? onTip(null) : show(e, true)) : undefined}
            >
              <span className="pf-who">
                <ProviderLogo id={s.provider_id} size={20} />
                <span>{name}</span>
              </span>
              {measured ? (
                <>
                  <span className="pf-track" aria-hidden>
                    <span className="pf-fill bricks" style={{ "--w": pos(f.median!) } as CSSProperties} />
                    <span className="pf-tick" style={{ "--at": pos(f.bad_end!) } as CSSProperties} />
                  </span>
                  <span className="pf-val" aria-hidden>
                    {num(f.median!, lang)}
                  </span>
                  <span className="sr-only">{lines.slice(0, 2).join(fa ? "، " : ", ")}</span>
                </>
              ) : (
                <span className="pf-none">{t(f ? "pfNoAnswer" : "pfNotMeasured")}</span>
              )}
            </li>
          );
        })}
      </ul>
    </figure>
  );
}

/** The same figures as a table: a column per server, the typical value with the bad end of the week under it. */
function GroupTable({ group, title, measures, servers }: { group: string; title: Key; measures: Measure[]; servers: Server[] }) {
  const { t, lang } = useT();
  const fa = lang === "fa";
  const siteRows = group === "sites" ? sitesOf(servers) : [];
  return (
    <div className="sb-table-wrap reveal" style={at(1)} tabIndex={0} role="region" aria-label={t(title)}>
      <table className="sb-table pf-table">
        <thead>
          <tr>
            <th scope="col">{t(group === "sites" ? "pfColService" : "pfColWhat")}</th>
            {servers.map((s) => (
              <ServerHead key={s.label} s={s} />
            ))}
          </tr>
        </thead>
        <tbody>
          {siteRows.map(([key, cells], r) => {
            const first = cells.find(Boolean)!;
            return (
              <tr key={key} style={at(r)}>
                <th scope="row">
                  <bdi>{fa ? first.name_fa : first.name_en}</bdi>
                </th>
                {cells.map((v, i) => (
                  <td key={i}>{v ? <SiteCell v={v} /> : "—"}</td>
                ))}
              </tr>
            );
          })}
          {measures.map(({ key, first, cells }, r) => (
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
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The developer services as a grid: a row per service, a column per server, a problem shaded so it stands out. */
function SitesGrid({ servers }: { servers: Server[] }) {
  const { t, lang } = useT();
  const fa = lang === "fa";
  return (
    <>
      <div className="sb-table-wrap pf-grid-wrap reveal" style={at(1)} tabIndex={0} role="region" aria-label={t("pfGroupSites")}>
        <table className="sb-table pf-table pf-grid">
          <thead>
            <tr>
              <th scope="col">{t("pfColService")}</th>
              {servers.map((s) => (
                <ServerHead key={s.label} s={s} />
              ))}
            </tr>
          </thead>
          <tbody>
            {sitesOf(servers).map(([key, cells], r) => {
              const first = cells.find(Boolean)!;
              return (
                <tr key={key} style={at(r)}>
                  <th scope="row">
                    <bdi>{fa ? first.name_fa : first.name_en}</bdi>
                  </th>
                  {cells.map((v, i) => (
                    <td key={i}>{v ? <SiteMark v={v} /> : <span className="pf-s pf-s-none">—</span>}</td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <ul className="pf-key reveal" style={at(2)}>
        <li>
          <span className="pf-s pf-s-ok pf-s-key" aria-hidden>
            <span className="pf-s-main">
              <span className="pf-s-mark">✓</span>
              {num(420, lang)}
            </span>
          </span>
          {t("pfKeyOk")}
        </li>
        <li>
          <span className="pf-s pf-s-ok pf-s-key" aria-hidden>
            <span className="pf-s-sub">{fill(t("pfSitePct"), { v: localizeDigits("85", lang) })}</span>
          </span>
          {t("pfKeyShare")}
        </li>
        {(["refused", "filtered", "no_answer"] as const).map((u) => (
          <li key={u}>
            <span className={`pf-s pf-s-${SITE_TONE[u]} pf-s-key`} aria-hidden>
              <span className="pf-s-main">
                <span className="pf-s-mark">{SITE_MARK[u]}</span>
                {t(SITE_SHORT[u])}
              </span>
            </span>
            {t(SITE_WORDS[u])}
          </li>
        ))}
      </ul>
    </>
  );
}

/** One test in the list: who, what size, when, who paid, and its report; the rest opens under it. */
function TestLine({ s, generatedAt }: { s: Server; generatedAt: string }) {
  const { t, lang } = useT();
  const fa = lang === "fa";
  const [open, setOpen] = useState(false);
  const weekEnds = s.finished ? null : firstWeekEnds(s, generatedAt);
  const paid = s.in_use ? "pfPaidInUse" : s.paid_by === "pendar" ? "pfPaidPendar" : s.paid_by === "provider" ? "pfPaidProvider" : null;
  const id = `pf-test-${s.label}`;
  return (
    <li className="pf-test">
      <div className="pf-test-main">
        <span className="pf-test-who">
          <ProviderLogo id={s.provider_id} size={30} />
          <span>
            <strong>{fa ? s.name_fa : s.name_en}</strong>
            <span className="note">
              {fill(t("pfSize"), { cpus: localizeDigits(String(s.cpus), lang), memory: localizeDigits(String(s.memory_gb), lang) })}
            </span>
          </span>
        </span>
        <span className="pf-test-when">
          <span>
            {s.finished
              ? fill(t("pfPeriod"), { first: shortDay(s.first, lang), last: shortDay(s.last, lang) })
              : fill(t("pfSince"), { first: shortDay(s.first, lang) })}
          </span>
          <span className="note">{fill(t(s.finished ? "pfRunsDone" : "pfRunsSoFar"), { runs: count(s.runs, lang) })}</span>
        </span>
        <span className="pf-test-paid note">{paid && t(paid)}</span>
        <span className="pf-test-actions">
          {s.report && (
            <a className="btn btn-sm" href={report(s.report)}>
              {t("pfReport")}
            </a>
          )}
          <button type="button" className="btn btn-ghost btn-sm pf-test-toggle" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
            {t("pfAbout")}
            <span className="pf-test-chevron" aria-hidden />
          </button>
        </span>
      </div>
      {open && (
        <div className="pf-test-more" id={id}>
          <p>{fa ? s.how_fa : s.how_en}</p>
          <p className="note">
            {/* not a middle dot in Persian: beside Persian digits it reads as a zero (۰), "· ۲ اجرا" as "۲۰ اجرا" */}
            {fill(t("pfRuns"), { runs: count(s.runs, lang), first: day(s.first, lang), last: day(s.last, lang) })}
          </p>
          {weekEnds && (
            <p className="note">
              <strong>{fill(t("pfFirstWeek"), { date: day(weekEnds, lang) })}</strong>
            </p>
          )}
        </div>
      )}
    </li>
  );
}

/** The tests behind the figures: the ones still running, then the finished ones, each a line. */
function Tests({ data }: { data: Data }) {
  const { t, lang } = useT();
  const running = data.servers.filter((s) => !s.finished);
  const finished = data.servers.filter((s) => s.finished);
  const groups: [string, Key, Server[]][] = [
    ["running", "pfTestsRunning", running],
    ["finished", "pfTestsFinished", finished],
  ];
  return (
    <section className="pf-tests" aria-label={t("pfTests")}>
      {groups.map(
        ([kind, title, servers], g) =>
          servers.length > 0 && (
            <div key={kind} className={`pf-tests-group pf-tests-${kind}`} style={at(g)}>
              <div className="pf-tests-head">
                <h2>
                  <span className="pf-dot" aria-hidden />
                  {t(title)}
                  <span className="pf-tests-count">{localizeDigits(String(servers.length), lang)}</span>
                </h2>
                {kind === "finished" && (
                  <p className="note">
                    {t("pfTestsFinishedNote")} <a href={REPORTS}>{t("pfAllReports")}</a>
                  </p>
                )}
              </div>
              <ul className="pf-test-list">
                {servers.map((s) => (
                  <TestLine key={s.label} s={s} generatedAt={data.generated_at} />
                ))}
              </ul>
            </div>
          ),
      )}
    </section>
  );
}

/** The section links, held at the top of the screen; the one being read is marked. */
function Jump({ groups }: { groups: [string, Key, Key][] }) {
  const { t } = useT();
  const [current, setCurrent] = useState<string | null>(null);
  useEffect(() => {
    if (!("IntersectionObserver" in window)) return;
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) setCurrent(e.target.id);
      },
      // the section crossing the upper middle of the screen is the one being read
      { rootMargin: "-30% 0px -60% 0px" },
    );
    document.querySelectorAll(".pf-group[id]").forEach((g) => io.observe(g));
    return () => io.disconnect();
  }, []);
  useEffect(() => {
    // the marked link stays in sight on a phone, where the links scroll sideways
    document.querySelector<HTMLElement>(`.pf-jump a[aria-current="true"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [current]);
  return (
    <nav className="pf-jump" aria-label={t("pfJump")}>
      {groups.map(([group, , short]) => (
        <a key={group} href={`#pf-${group}`} aria-current={current === `pf-${group}` ? "true" : undefined}>
          {t(short)}
        </a>
      ))}
    </nav>
  );
}

function Results({ data }: { data: Data }) {
  const { t, lang } = useT();
  const fa = lang === "fa";
  const all = data.servers;
  const labels = useMemo(() => all.map((s) => s.label), [all]);
  const [start] = useState(() => fromAddress(labels));
  const [picked, setPicked] = useState<string[]>(start.picked);
  const [view, setView] = useState<View>(start.view);
  const [tip, setTip] = useState<Tip | null>(null);
  const servers = all.filter((s) => picked.includes(s.label));
  useEffect(() => toAddress(picked, labels.length, view), [picked, view, labels.length]);
  // a tapped row's figures stay until the page moves or something else is tapped
  useEffect(() => {
    if (!tip?.pinned) return;
    const away = (e: Event) => {
      if (!(e.target instanceof Element) || !e.target.closest(".pf-row")) setTip(null);
    };
    const close = () => setTip(null);
    document.addEventListener("pointerdown", away);
    window.addEventListener("scroll", close, { passive: true, once: true });
    return () => {
      document.removeEventListener("pointerdown", away);
      window.removeEventListener("scroll", close);
    };
  }, [tip?.pinned]);
  const toggle = (label: string) =>
    setPicked((p) => (p.includes(label) ? (p.length > 1 ? p.filter((l) => l !== label) : p) : labels.filter((l) => l === label || p.includes(l))));
  // here, not in the page: the tables are only on the page once the figures have arrived
  useReveal();
  return (
    <>
      <Tests data={data} />

      <section className="pf-controls" aria-label={t("pfPick")}>
        <div className="pf-control">
          <p className="pf-control-label" id="pf-pick">
            {t("pfPick")}
          </p>
          <div className="pr-chips" role="group" aria-labelledby="pf-pick">
            {all.map((s) => (
              <label key={s.label} className="pr-chip pf-chip">
                <input type="checkbox" checked={picked.includes(s.label)} onChange={() => toggle(s.label)} />
                <span>
                  <ProviderLogo id={s.provider_id} size={20} />
                  {fa ? s.name_fa : s.name_en}
                </span>
              </label>
            ))}
            {picked.length < labels.length && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setPicked(labels)}>
                {t("pfPickAll")}
              </button>
            )}
          </div>
        </div>
        <div className="pf-control pf-control-row">
          <div className="pr-chips" role="radiogroup" aria-label={t("pfView")}>
            {(["chart", "table"] as const).map((v) => (
              <label key={v} className="pr-chip">
                <input type="radio" name="pf-view" checked={view === v} onChange={() => setView(v)} />
                <span>{t(v === "chart" ? "pfViewChart" : "pfViewTable")}</span>
              </label>
            ))}
          </div>
          {view === "chart" && (
            <ul className="pf-key" aria-hidden>
              <li>
                <span className="pf-key-bar bricks" />
                {t("pfKeyUsual")}
              </li>
              <li>
                <span className="pf-key-tick" />
                {t("pfKeyBad")}
              </li>
              <li className="pf-key-hint">{t("pfKeyTap")}</li>
            </ul>
          )}
        </div>
      </section>

      <Jump groups={GROUPS} />

      {GROUPS.map(([group, title]) => {
        const measures = measuresOf(group, servers);
        const any = servers.some((s) => s.groups.includes(group));
        return (
          <section key={group} id={`pf-${group}`} className="pf-group" data-reveal>
            <h2 className="reveal" style={at(0)}>
              {t(title)}
            </h2>
            <p className="note pf-why reveal" style={at(1)}>
              {t(`${title}Why` as Key)}
            </p>
            {!any ? (
              <p className="muted reveal" style={at(2)}>
                {t(LOAD_GROUPS.has(group) ? "pfNotYetLoad" : "pfNotYet")}
              </p>
            ) : view === "table" ? (
              <GroupTable group={group} title={title} measures={measures} servers={servers} />
            ) : group === "sites" ? (
              <SitesGrid servers={servers} />
            ) : (
              <div className="pf-measures reveal" style={at(2)}>
                {measures.map((m, k) => (
                  <MeasureChart key={m.key} m={m} servers={servers} index={k} tip={tip} onTip={setTip} />
                ))}
              </div>
            )}
          </section>
        );
      })}
      {tip && (
        <div className="viz-tip pf-tip" role="status" style={{ left: tip.x, top: tip.y }}>
          <strong className="viz-tip-value">{tip.title}</strong>
          {tip.lines.map((l) => (
            <span key={l} className="viz-tip-label">
              {l}
            </span>
          ))}
        </div>
      )}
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
            <a href={REPORTS}>{t("pfAllReports")}</a>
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
