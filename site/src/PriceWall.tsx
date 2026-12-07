/**
 * The landing page's hero picture: a wall laid from today's prices (public/prices.json, written by the server twice a
 * day). Each course is one server size with 50 GB of disk, each brick one provider's monthly price for it, as long as
 * its share of the course: the cheapest is a short glaze brick, the dearest a long dark one. Pick a course to see how
 * far apart its prices are, and open its full comparison on the price page. Every figure is read, never worked out
 * here beyond the brick lengths.
 */
import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { formatWhole, localizeDigits } from "./format";
import { PRICES, PRICES_JSON } from "./links";
import { useT } from "./strings";

interface Offer {
  provider_id: string;
  monthly_toman: string;
  times_cheapest: string;
}
interface Size {
  cpu: number;
  ram_gb: number;
  disk_gb: number;
  offers: Offer[];
}
interface PriceData {
  catalog_date: string;
  providers: Record<string, { name_fa: string; name_en: string }>;
  sizes: Size[];
}

/** The wall shows the sizes with this much disk (the price page's default, and the size people open most). */
const DISK = 50;
/** The course picked when the page opens: 2 vCPU, 4 GB. */
const FIRST = { cpu: 2, ram: 4 };

/** How dark a brick is, from how many times the cheapest it costs: 0 is the cheapest (glaze), 5 the dearest. */
function tier(times: number): number {
  if (times <= 1) return 0;
  if (times < 1.5) return 1;
  if (times < 2) return 2;
  if (times < 3) return 3;
  if (times < 4.5) return 4;
  return 5;
}

/** Bricks for the wall before the prices arrive: an unlaid wall of the same size, so nothing jumps. */
const BLANK = Array.from({ length: 15 }, (_, r) => Array.from({ length: 9 }, (_, i) => 2 + ((r * 7 + i * 5) % 9)));

/** A date from prices.json (YYYY-MM-DD) as people say it: 16 Azar 1405 in Persian. */
function day(iso: string, lang: "fa" | "en"): string {
  const d = new Date(`${iso}T12:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(lang === "fa" ? "fa-IR-u-ca-persian" : "en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "Asia/Tehran",
  }).format(d);
}

export function usePrices(): { data: PriceData | null; failed: boolean } {
  const [data, setData] = useState<PriceData | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    fetch(PRICES_JSON, { cache: "no-cache" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d: PriceData) => live && setData(d))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, []);
  return { data, failed };
}

export function PricesDate({ data }: { data: PriceData | null }) {
  const { t, lang } = useT();
  return (
    <span className="badge lp-new">
      {t("lpWallToday")}
      {data ? `: ${day(data.catalog_date, lang)}` : ""}
    </span>
  );
}

export function PriceWall({ data, failed }: { data: PriceData | null; failed: boolean }) {
  const { t, lang } = useT();
  const fa = lang === "fa";
  const n = (s: string) => localizeDigits(s, lang);
  const times = (s: string) => n(s).replace(".", fa ? "٫" : ".");
  const name = (pid: string) => {
    const p = data?.providers[pid];
    return p ? (fa ? p.name_fa : p.name_en) : pid;
  };

  const courses = useMemo(
    () =>
      (data?.sizes ?? [])
        .filter((s) => s.disk_gb === DISK && s.offers.length > 0)
        .sort((a, b) => a.cpu - b.cpu || a.ram_gb - b.ram_gb)
        .map((s) => ({
          ...s,
          offers: [...s.offers].sort((a, b) => Number(a.monthly_toman) - Number(b.monthly_toman)),
        })),
    [data],
  );
  const [picked, setPicked] = useState<number | null>(null);
  const [pointed, setPointed] = useState<Offer | null>(null);
  const first = courses.findIndex((c) => c.cpu === FIRST.cpu && c.ram_gb === FIRST.ram);
  const at = picked ?? (first >= 0 ? first : 0);
  const course = courses[at];

  const pick = (i: number) => {
    setPicked(i);
    setPointed(null);
  };
  const sizeText = (c: Size) => t("lpWallSize").replace("{cpu}", n(String(c.cpu))).replace("{ram}", n(String(c.ram_gb)));
  const toman = (o: Offer) => formatWhole(String(Math.round(Number(o.monthly_toman))), lang);

  const rows = data ? courses.length : BLANK.length;
  return (
    <figure className="pw" aria-label={t("lpWallLabel")}>
      <div className={`pw-wall${data ? " is-laid" : ""}`} onMouseLeave={() => setPointed(null)}>
        {data
          ? courses.map((c, r) => (
              <button
                key={`${c.cpu}-${c.ram_gb}`}
                type="button"
                className="pw-course"
                aria-pressed={r === at}
                aria-label={`${sizeText(c)}: ${toman(c.offers[0])} – ${toman(c.offers[c.offers.length - 1])} ${t("lpWallToman")}`}
                onClick={() => pick(r)}
              >
                <span className="pw-label" aria-hidden>
                  {sizeText(c)}
                </span>
                <span className="pw-bricks" aria-hidden>
                  {c.offers.map((o, i) => (
                    <span
                      key={o.provider_id}
                      className="pw-b"
                      data-tier={tier(Number(o.times_cheapest))}
                      data-pointed={pointed === o || undefined}
                      style={{ flexGrow: Number(o.monthly_toman), "--r": rows - 1 - r, "--c": i } as CSSProperties}
                      onMouseEnter={() => setPointed(o)}
                      onClick={(e) => {
                        e.stopPropagation();
                        setPicked(r);
                        setPointed(o);
                      }}
                    />
                  ))}
                </span>
              </button>
            ))
          : BLANK.map((bricks, r) => (
              <div key={r} className="pw-course" aria-hidden>
                <span className="pw-label" />
                <span className="pw-bricks">
                  {bricks.map((w, i) => (
                    <span key={i} className="pw-b" style={{ flexGrow: w }} />
                  ))}
                </span>
              </div>
            ))}
      </div>

      <figcaption className="pw-read" aria-live="polite">
        {course ? (
          <>
            <div className="pw-gap">
              <strong>{fill(t("lpWallTimes"), { x: times(course.offers[course.offers.length - 1].times_cheapest) })}</strong>
              <span>{t("lpWallTimesWhat")}</span>
            </div>
            <div className="pw-facts">
              <p className="pw-size">{fill(t("lpWallFor"), { size: sizeText(course), disk: n(String(DISK)), count: n(String(course.offers.length)) })}</p>
              <p>
                {fill(t("lpWallRange"), { low: toman(course.offers[0]), high: toman(course.offers[course.offers.length - 1]) })}
              </p>
              <p className="pw-who">
                {pointed && course.offers.includes(pointed)
                  ? fill(Number(pointed.times_cheapest) <= 1 ? t("lpWallPointedCheapest") : t("lpWallPointed"), {
                      who: name(pointed.provider_id),
                      price: toman(pointed),
                      x: times(pointed.times_cheapest),
                    })
                  : fill(t("lpWallEnds"), { low: name(course.offers[0].provider_id), high: name(course.offers[course.offers.length - 1].provider_id) })}
              </p>
              <a className="pw-more" href={`${PRICES}?cpu=${course.cpu}&ram=${course.ram_gb}&disk=${DISK}`}>
                {t("lpWallMore")}
              </a>
            </div>
          </>
        ) : (
          <p className="muted">{failed ? t("lpWallFailed") : t("lpWallLoading")}</p>
        )}
        <p className="pw-key">
          <span className="pw-swatch" data-tier="0" aria-hidden /> {t("lpWallKeyCheap")}
          <span className="pw-swatch pw-swatch-ramp" aria-hidden /> {t("lpWallKeyDear")}
          <span className="pw-how">{t("lpWallHow")}</span>
        </p>
      </figcaption>
    </figure>
  );
}

const fill = (s: string, vars: Record<string, string>) => s.replace(/\{(\w+)\}/g, (_, k: string) => vars[k] ?? "");
