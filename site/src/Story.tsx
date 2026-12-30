/**
 * The landing page's opening, in the manner of Pendar's other product pages (Layla, Scout): the name laid in pixel
 * bricks, then a story told while scrolling, each scene pinned with a card that plays it out on today's real data
 * (prices.json, performance.json, changes.json; all written on the server). Scenes read their progress from --p, which
 * useSceneProgress sets from the scroll position; with reduced motion every scene simply shows its end.
 */
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from "react";
import { Icon } from "./Icon";
import { ProviderLogo } from "./Logo";
import { formatWhole, localizeDigits } from "./format";
import { CHANGES_JSON, PERFORMANCE, PERFORMANCE_JSON, PRICES, PRICES_JSON, TELEGRAM } from "./links";
import { useT, type Key } from "./strings";

// ---- «صرفه» on Pendar's 10-unit grid, as «پندار», «کاوش» and «لیلا» are drawn: ص ر ف ه, with ف's dot a glaze tile.
// Drawn as a picture: '#' a brick, 'o' a glaze tile, '.' empty; rows top to bottom, the word reading right to left.
const MARK_PICTURE = `
.....o..........
................
.#..###.....####
#.#.#.#....##..#
#######..#######
.........#......
........##......
`;

function readMark(picture: string) {
  const rows = picture.split(/\r?\n/).filter((r) => r.length > 0);
  const bricks: [number, number][] = [];
  const glaze: [number, number][] = [];
  rows.forEach((row, y) =>
    [...row].forEach((c, x) => {
      if (c === "#") bricks.push([x * 10, y * 10]);
      else if (c === "o") glaze.push([x * 10, y * 10]);
    }),
  );
  // laid in reading order: right to left, then top to bottom
  bricks.sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  return { bricks, glaze, cols: Math.max(...rows.map((r) => r.length)), rows: rows.length };
}
const MARK = readMark(MARK_PICTURE);

/** A repeatable scatter for brick i: where it flies in from. */
const rnd = (i: number, k: number) => {
  const v = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453;
  return v - Math.floor(v);
};

/** Loose bricks drifting up behind the hero, as the stars drift on Layla's page. */
const DUST = Array.from({ length: 26 }, (_, i) => ({
  x: `${Math.round(rnd(i, 1) * 100)}%`,
  w: `${6 + Math.round(rnd(i, 2) * 14)}px`,
  d: `${22 + Math.round(rnd(i, 3) * 26)}s`,
  o: rnd(i, 4).toFixed(3),
  glaze: i % 9 === 4,
}));

// ---- data

interface Offer {
  provider_id: string;
  kind: string;
  plan: string | null;
  plan_name: string | null;
  cpu: string;
  ram_gb: string;
  disk_gb: string;
  monthly_toman: string;
  times_cheapest: string;
  cpu_shared: boolean | null;
  disk_type: string | null;
  traffic: string;
  included_traffic_gb: string | null;
  conditions: { id: string }[];
}
interface PriceData {
  providers: Record<string, { name_fa: string; name_en: string }>;
  sizes: { cpu: number; ram_gb: number; disk_gb: number; offers: Offer[] }[];
  live_read?: Record<string, string>;
}
interface PerfData {
  generated_at: string;
  servers: { label: string; provider_id: string; name_fa: string; name_en: string; first: string; finished?: boolean }[];
}
interface ChangeEvent {
  at: string;
  provider_id: string;
  source: string;
  direction?: string | null;
  typical_percent?: string | null;
  counts?: { changed: number };
}
interface ChangeData {
  providers: Record<string, { name_fa: string; name_en: string }>;
  events: ChangeEvent[];
}

function useJson<T>(url: string): T | null {
  const [data, setData] = useState<T | null>(null);
  useEffect(() => {
    let live = true;
    fetch(url, { cache: "no-cache" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d: T) => live && setData(d))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [url]);
  return data;
}

/** The size the story follows, the price page's default: one every provider sells a plan of, so each bar is the
 * same vCPUs and memory and none is a bigger plan standing in for a size the provider doesn't sell. */
const SIZE = { cpu: 2, ram: 4, disk: 25 };

/** How many providers a card shows, and how many test servers. Each card is pinned inside one screen, so it can't grow
 * with the list: past these, the rest are counted in one line, and the price and performance pages have them all. */
const SHOWN = 6;
const SERVERS_SHOWN = 4;

/** Sets --p (0 to 1) on every .st-scene inside `root`: how far the reader has scrolled through it while it is pinned. */
function useSceneProgress(root: RefObject<HTMLElement | null>) {
  useLayoutEffect(() => {
    const el = root.current;
    if (!el) return;
    const scenes = [...el.querySelectorAll<HTMLElement>(".st-scene")];
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    const update = () => {
      frame = 0;
      const vh = window.innerHeight;
      for (const s of scenes) {
        const r = s.getBoundingClientRect();
        const p = still ? 1 : Math.min(1, Math.max(0, (vh * 0.2 - r.top) / Math.max(1, r.height - vh * 0.8)));
        s.style.setProperty("--p", p.toFixed(4));
      }
    };
    const later = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", later, { passive: true });
    window.addEventListener("resize", later);
    return () => {
      window.removeEventListener("scroll", later);
      window.removeEventListener("resize", later);
      if (frame) cancelAnimationFrame(frame);
    };
  }, [root]);
}

const at = (v: number) => ({ "--at": v }) as CSSProperties;
const fill = (s: string, vars: Record<string, string>) => s.replace(/\{(\w+)\}/g, (_, k: string) => vars[k] ?? "");

/** The sentence for a change: with its typical percentage only when the change record has one. */
function changeLine(direction: string | null | undefined, hasPercent: boolean): Key {
  if (direction === "up") return hasPercent ? "stUp" : "stUpPlain";
  if (direction === "down") return hasPercent ? "stDown" : "stDownPlain";
  return "stMixed";
}

function Scene({ title, body, children }: { title: Key; body: Key; children: ReactNode }) {
  const { t } = useT();
  return (
    <section className="st-scene">
      <div className="st-pin">
        <div className="st-copy">
          <h2>{t(title)}</h2>
          <p>{t(body)}</p>
        </div>
        <div className="st-card">{children}</div>
      </div>
    </section>
  );
}

export function Story() {
  const { t, lang } = useT();
  const fa = lang === "fa";
  const n = (s: string | number) => localizeDigits(String(s), lang);
  const times = (s: string) => n(s).replace(".", fa ? "٫" : ".");
  const prices = useJson<PriceData>(PRICES_JSON);
  const perf = useJson<PerfData>(PERFORMANCE_JSON);
  const changes = useJson<ChangeData>(CHANGES_JSON);
  const story = useRef<HTMLDivElement>(null);
  useSceneProgress(story);

  const name = (pid: string) => {
    const p = prices?.providers[pid] ?? changes?.providers[pid];
    return p ? (fa ? p.name_fa : p.name_en) : pid;
  };
  // a provider whose last read is more than a day and a half older than the newest one: read by hand, or falling behind
  const newest = Math.max(0, ...Object.values(prices?.live_read ?? {}).map((v) => Date.parse(v)));
  const behind = (pid: string) => {
    const v = prices?.live_read?.[pid];
    return !v || newest - Date.parse(v) > 36 * 3_600_000;
  };
  const toman = (o: Offer) => formatWhole(String(Math.round(Number(o.monthly_toman))), lang);
  // what each bar's price buys: the plan's name and its own size, which can be more disk than asked
  const planName = (o: Offer) => (o.kind === "plan" ? (o.plan_name ?? o.plan) : null);
  const planSize = (o: Offer) => fill(t("stPlanSize"), { cpu: n(o.cpu), ram: n(o.ram_gb), disk: n(o.disk_gb) });
  const bigger = (o: Offer) => Number(o.cpu) > SIZE.cpu || Number(o.ram_gb) > SIZE.ram;
  const day = (iso: string, withTime = false) =>
    new Intl.DateTimeFormat(fa ? "fa-IR-u-ca-persian" : "en-GB", {
      day: "numeric",
      month: "long",
      ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
      timeZone: "Asia/Tehran",
    }).format(new Date(iso));

  // the offers for the story's size: in the providers' own order first (as read), and cheapest first (as laid)
  const offers = useMemo(() => {
    const size = prices?.sizes.find((s) => s.cpu === SIZE.cpu && s.ram_gb === SIZE.ram && s.disk_gb === SIZE.disk);
    if (!size || !prices) return null;
    const order = Object.keys(prices.providers);
    const asRead = [...size.offers].sort((a, b) => order.indexOf(a.provider_id) - order.indexOf(b.provider_id));
    const sorted = [...size.offers].sort((a, b) => Number(a.monthly_toman) - Number(b.monthly_toman));
    // laid side by side: the cheapest ones and the dearest, so the gap the card names is the one it shows
    const laid = sorted.length > SHOWN ? [...sorted.slice(0, SHOWN - 1), sorted[sorted.length - 1]] : sorted;
    return {
      asRead,
      sorted,
      laid,
      laidAsRead: asRead.filter((o) => laid.includes(o)),
      between: sorted.length - laid.length,
      max: Number(sorted[sorted.length - 1].monthly_toman),
    };
  }, [prices]);

  // the reads the card shows: the first providers in their own order; if one is behind and isn't among them, it
  // takes the last place, since the scene says a read that falls behind shows
  const reads = (() => {
    const all = offers?.asRead ?? [];
    let shown = all.slice(0, SHOWN);
    if (!shown.some((o) => behind(o.provider_id))) {
      const late = all.slice(SHOWN).find((o) => behind(o.provider_id));
      if (late) shown = [...shown.slice(0, SHOWN - 1), late];
    }
    return { shown, more: all.length - shown.length };
  })();

  const tags = (o: Offer): string[] => {
    const out: string[] = [];
    out.push(t(o.cpu_shared === true ? "stTagShared" : o.cpu_shared === false ? "stTagDedicated" : "stTagCpuUnknown"));
    const disk = { ssd: "SSD", hot_ssd: "SSD", nvme: "NVMe", hdd: "HDD", sas: "SAS" }[o.disk_type ?? ""];
    if (disk) out.push(fill(t("stTagDisk"), { type: disk }));
    if (o.traffic === "included_quota" && o.included_traffic_gb) out.push(fill(t("stTagQuota"), { gb: n(o.included_traffic_gb) }));
    else if (o.traffic === "unlimited") out.push(t("stTagUnlimited"));
    else if (o.traffic === "metered" || o.traffic === "metered_download") out.push(t("stTagMetered"));
    else out.push(t("stTagTrafficUnknown"));
    for (const c of o.conditions) {
      const k = (
        {
          ipv4_priced: "stTagIpv4",
          setup_fee: "stTagSetup",
          thirty_day_plan: "stTag30",
        } as Record<string, Key>
      )[c.id];
      if (k) out.push(t(k));
    }
    return out;
  };

  const recent = useMemo(
    () =>
      (changes?.events ?? [])
        .filter((e) => (e.source === "read" || e.source === "file") && e.direction && e.counts?.changed)
        .sort((a, b) => b.at.localeCompare(a.at))
        .slice(0, 4),
    [changes],
  );

  const tested = useMemo(() => {
    if (!perf) return [];
    const now = Date.parse(perf.generated_at);
    // the newest tests, in the page's order
    const newest = [...perf.servers].sort((a, b) => b.first.localeCompare(a.first)).slice(0, SERVERS_SHOWN);
    return perf.servers
      .filter((s) => newest.includes(s))
      .map((s) => ({
        ...s,
        day: Math.min(7, Math.max(1, Math.floor((now - Date.parse(s.first)) / 86_400_000) + 1)),
      }));
  }, [perf]);
  const moreServers = (perf?.servers.length ?? 0) - tested.length;

  return (
    <>
      <section className="st-hero">
        <div className="st-dust" aria-hidden>
          {DUST.map((d, i) => (
            <span
              key={i}
              className={d.glaze ? "is-glaze" : undefined}
              style={
                {
                  "--x": d.x,
                  "--w": d.w,
                  "--d": d.d,
                  "--o": d.o,
                } as CSSProperties
              }
            />
          ))}
        </div>
        <svg
          className="st-mark"
          viewBox={`-5 -5 ${MARK.cols * 10 + 10} ${MARK.rows * 10 + 10}`}
          style={{ "--cols": MARK.cols } as CSSProperties}
          shapeRendering="crispEdges"
          role="img"
          aria-label={t("appName")}
        >
          {MARK.bricks.map(([x, y], i) => (
            <rect
              key={`${x}-${y}`}
              x={x}
              y={y}
              width={10}
              height={10}
              style={
                {
                  "--i": i,
                  "--dx": `${Math.round((rnd(i, 5) - 0.5) * 320)}px`,
                  "--dy": `${Math.round((rnd(i, 6) - 0.5) * 220)}px`,
                  "--rot": `${Math.round((rnd(i, 7) - 0.5) * 240)}deg`,
                } as CSSProperties
              }
            />
          ))}
          {MARK.glaze.map(([x, y], k) => (
            <rect
              key={`g${x}-${y}`}
              className="st-mark-glaze"
              x={x}
              y={y}
              width={10}
              height={10}
              style={{ "--n": MARK.bricks.length + k * 3 } as CSSProperties}
            />
          ))}
        </svg>
        <h1 className="st-title">
          {t("stTitleA")} <span>{t("stTitleB")}</span>
        </h1>
        <p className="st-sub">{t("stSub")}</p>
        <div className="st-ctas">
          <a className="btn btn-primary btn-lg" href={PRICES}>
            {t("stCtaPrices")} <Icon name="arrow-forward" />
          </a>
          <a className="btn btn-lg" href={PERFORMANCE}>
            {t("stCtaPerf")}
          </a>
        </div>
        <a className="st-cue" href="#story">
          {t("stCue")} <Icon name="arrow-down" />
        </a>
      </section>

      <div id="story" className="st-story" ref={story}>
        <Scene title="stS1T" body="stS1B">
          <p className="st-card-label">{t("stNeedCard")}</p>
          <dl className="st-spec">
            {(
              [
                ["stCpu", fill(t("stCores"), { n: n(SIZE.cpu) }), 0.06],
                ["stRam", fill(t("stGb"), { n: n(SIZE.ram) }), 0.22],
                ["stDisk", fill(t("stGb"), { n: n(SIZE.disk) }), 0.38],
              ] as [Key, string, number][]
            ).map(([label, value, a]) => (
              <div key={label} className="st-item" style={at(a)}>
                <dt>{t(label)}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <p className="st-item st-ask" style={at(0.6)}>
            <Icon name="search" /> {t("stNeedAsk")}
          </p>
        </Scene>

        <Scene title="stS2T" body="stS2B">
          <p className="st-card-label">{t("stReadCard")}</p>
          <ul className="st-read">
            {reads.shown.map((o, i) => (
              <li key={o.provider_id} className="st-item" data-behind={behind(o.provider_id) || undefined} style={at(0.04 + i * 0.075)}>
                <span className="st-tick">
                  <Icon name={behind(o.provider_id) ? "clock" : "check"} />
                </span>
                <ProviderLogo id={o.provider_id} />
                <strong>{name(o.provider_id)}</strong>
                <span className="st-when">{prices?.live_read?.[o.provider_id] ? day(prices.live_read[o.provider_id], true) : ""}</span>
              </li>
            ))}
          </ul>
          {reads.more > 0 && (
            <a className="st-item st-more" href={PRICES} style={at(0.04 + reads.shown.length * 0.075)}>
              {fill(t("stMore"), { n: n(reads.more) })} <Icon name="arrow-forward" />
            </a>
          )}
        </Scene>

        <Scene title="stS3T" body="stS3B">
          <p className="st-card-label">
            {fill(t("stSortCard"), {
              cpu: n(SIZE.cpu),
              ram: n(SIZE.ram),
              disk: n(SIZE.disk),
            })}
          </p>
          {offers && (
            <>
              <div className="st-sort" data-more={offers.between > 0 || undefined} style={{ "--rows": offers.laid.length } as CSSProperties}>
                {offers.laidAsRead.map((o, i) => (
                  <div
                    key={o.provider_id}
                    className="st-row"
                    data-cheapest={offers.sorted[0] === o || undefined}
                    data-tone={Math.min(5, Math.round(Number(o.times_cheapest)))}
                    style={
                      {
                        "--from": i,
                        "--to": offers.laid.indexOf(o),
                        // the dearest sits under the line that counts the providers left out
                        "--skip": offers.between > 0 && o === offers.laid[offers.laid.length - 1] ? 1 : 0,
                        "--w": ((Number(o.monthly_toman) / offers.max) * 100).toFixed(2),
                      } as CSSProperties
                    }
                  >
                    <span className="st-row-name">
                      <ProviderLogo id={o.provider_id} size={18} />
                      <span>{name(o.provider_id)}</span>
                    </span>
                    <span className="st-track">
                      <span className="st-fill" />
                    </span>
                    <span className="st-row-price">{toman(o)}</span>
                    {/* name and size each in its own <bdi>, so a Latin plan name never reorders the Persian size */}
                    <span className="st-row-plan">
                      {bigger(o) && <span className="st-row-bigger">{t("stBigger")}</span>}
                      {planName(o) && (
                        <>
                          <bdi className="st-row-plan-name">{planName(o)}</bdi>
                          {/* not a middle dot in Persian: before Persian digits it reads as a zero (۰), as on the
                              performance page; a Persian semicolon, against the name */}
                          <span className={fa ? "st-row-sep st-row-sep-fa" : "st-row-sep"} aria-hidden>
                            {fa ? "؛" : "·"}
                          </span>
                        </>
                      )}
                      <bdi className="st-row-plan-size">{planSize(o)}</bdi>
                    </span>
                  </div>
                ))}
                {offers.between > 0 && <p className="st-sort-more">{fill(t("stBetween"), { n: n(offers.between) })}</p>}
              </div>
              <p className="st-item st-gap" style={at(0.7)}>
                {fill(t("stTimes"), {
                  x: times(offers.sorted[offers.sorted.length - 1].times_cheapest),
                })}
              </p>
            </>
          )}
        </Scene>

        <Scene title="stS4T" body="stS4B">
          <p className="st-card-label">{t("stTermsCard")}</p>
          <ol className="st-terms">
            {(offers?.sorted.slice(0, 3) ?? []).map((o, i) => (
              <li key={o.provider_id} className="st-item" style={at(0.04 + i * 0.26)}>
                <div className="st-terms-head">
                  <strong className="st-who">
                    <ProviderLogo id={o.provider_id} />
                    {name(o.provider_id)}
                  </strong>
                  <span>
                    {toman(o)} {t("stToman")}
                  </span>
                </div>
                <ul>
                  {tags(o).map((tag, j) => (
                    <li key={tag} className="st-item" style={at(0.1 + i * 0.26 + j * 0.035)}>
                      {tag}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ol>
        </Scene>

        <Scene title="stS5T" body="stS5B">
          <p className="st-card-label">{t("stTestCard")}</p>
          <ul className="st-steps">
            {(["stStepCpu", "stStepMem", "stStepDisk", "stStepNet", "stStepDl"] as Key[]).map((k, i) => (
              <li key={k} className="st-item" style={at(0.04 + i * 0.09)}>
                <span className="st-tick">
                  <Icon name="check" />
                </span>
                {t(k)}
              </li>
            ))}
          </ul>
          <ul className="st-servers">
            {tested.map((s, i) => (
              <li key={s.label} className="st-item" style={{ ...at(0.52 + i * 0.12), "--days": s.day } as CSSProperties}>
                <span className="st-server-name st-who">
                  <ProviderLogo id={s.provider_id} />
                  {fa ? s.name_fa : s.name_en}
                </span>
                <span className="st-days">
                  {Array.from({ length: 7 }, (_, d) => (
                    <i key={d} data-done={d < s.day || undefined} style={{ "--d": d } as CSSProperties} />
                  ))}
                </span>
                <span className="st-day-text">
                  {s.finished ? t("stTestDone") : s.day >= 7 ? t("stWeekDone") : fill(t("stDay"), { d: n(s.day) })}
                </span>
              </li>
            ))}
          </ul>
          {moreServers > 0 && (
            <a className="st-item st-more" href={PERFORMANCE} style={at(Math.min(0.9, 0.52 + tested.length * 0.12))}>
              {fill(t("stMoreServers"), { n: n(moreServers) })} <Icon name="arrow-forward" />
            </a>
          )}
        </Scene>

        <Scene title="stS6T" body="stS6B">
          <p className="st-card-label">{t("stChangesCard")}</p>
          <ul className="st-changes">
            {recent.map((e, i) => (
              <li key={`${e.provider_id}-${e.at}`} className="st-item" data-dir={e.direction ?? undefined} style={at(0.06 + i * 0.16)}>
                <span className="st-arrow">
                  <Icon name={e.direction === "down" ? "arrow-down" : e.direction === "up" ? "arrow-up" : "refresh"} />
                </span>
                <strong className="st-who">
                  <ProviderLogo id={e.provider_id} />
                  {name(e.provider_id)}
                </strong>
                <span>
                  {fill(t(changeLine(e.direction, e.typical_percent != null)), {
                    n: n(e.counts?.changed ?? 0),
                    pct: n(e.typical_percent ?? ""),
                  })}
                </span>
                <span className="st-when">{day(e.at)}</span>
              </li>
            ))}
          </ul>
        </Scene>
      </div>

      <section className="st-end">
        <h2>{t("stEndT")}</h2>
        <div className="st-ctas">
          <a className="btn btn-primary btn-lg" href={PRICES}>
            {t("stCtaPrices")} <Icon name="arrow-forward" />
          </a>
          <a className="btn btn-lg" href={PERFORMANCE}>
            {t("stCtaPerf")}
          </a>
        </div>
        <a className="st-tg" href={TELEGRAM}>
          {t("stEndTg")} <Icon name="external" />
        </a>
      </section>
    </>
  );
}
