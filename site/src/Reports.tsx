/**
 * The reports page: the full report of each finished server test (src/report-list.ts), newest first. A report is read
 * on Pendar's own site, in the browser or as a PDF; this page is the way to it from Sarfeh. The figures of every
 * server side by side are on the performance page.
 */
import { Shell } from "./Shell";
import { localizeDigits } from "./format";
import { ProviderLogo } from "./Logo";
import type { Lang } from "./lang";
import { PENDAR_REPORTS, PERFORMANCE, PERFORMANCE_POLICY, TELEGRAM, report, reportCover, reportPdf } from "./links";
import { at, useReveal } from "./motion";
import { REPORT_LIST } from "./report-list";
import { useT } from "./strings";

const fill = (s: string, vars: Record<string, string>) => s.replace(/\{(\w+)\}/g, (_, k: string) => vars[k] ?? "");

/** A day as the reader's calendar writes it: ۷ دی ۱۴۰۵, or 28 December 2026. */
function day(iso: string, lang: Lang): string {
  const d = new Date(`${iso}T12:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(lang === "fa" ? "fa-IR-u-ca-persian" : "en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Tehran" }).format(d);
}

export function Reports() {
  const { t, lang } = useT();
  const k = lang === "fa" ? 0 : 1;
  useReveal();
  return (
    <Shell current="reports">
      <div className="pr-head">
        <h1>{t("rpTitle")}</h1>
        <p>{t("rpLead")}</p>
        {lang === "en" && <p className="note">{t("rpPersianOnly")}</p>}
      </div>
      <section className="rp-list" aria-label={t("rpTitle")}>
        {REPORT_LIST.map((r, i) => (
          <article key={r.slug} className="rp-item" style={at(i)}>
            {/* the cover repeats the title beside it: for the eye only, the heading is the link read aloud */}
            <a className="rp-cover" href={report(r.slug)} tabIndex={-1} aria-hidden>
              <img src={reportCover(r.slug)} alt="" width={794} height={1123} loading={i ? "lazy" : undefined} />
            </a>
            <div className="rp-copy">
              <ul className="rp-who">
                {r.servers.map((s) => (
                  <li key={s.provider_id}>
                    <ProviderLogo id={s.provider_id} size={24} />
                    {s.name[k]}
                  </li>
                ))}
              </ul>
              <h2>
                <a href={report(r.slug)}>{r.title[k]}</a>
              </h2>
              <p>{r.summary[k]}</p>
              <p className="note">
                {fill(t("rpMeta"), { date: day(r.published, lang), pages: localizeDigits(String(r.pages), lang) })}
              </p>
              <div className="rp-actions">
                <a className="btn btn-primary" href={report(r.slug)}>
                  {t("rpRead")}
                </a>
                <a className="btn" href={reportPdf(r.slug, r.pdf)}>
                  {t("rpPdf")}
                </a>
              </div>
            </div>
          </article>
        ))}
      </section>
      <section className="pr-method" data-reveal>
        <h2 className="reveal" style={at(0)}>
          {t("rpMoreTitle")}
        </h2>
        <ul className="pr-links reveal" style={at(1)}>
          <li>
            <a href={PERFORMANCE}>{t("rpToPerformance")}</a>
          </li>
          <li>
            <a href={PERFORMANCE_POLICY(lang)}>{t("pfPolicy")}</a>
          </li>
          <li>
            <a href={TELEGRAM}>{t("rpTelegram")}</a>
          </li>
          <li>
            <a href={PENDAR_REPORTS}>{t("rpAllPendar")}</a>
          </li>
        </ul>
      </section>
    </Shell>
  );
}
