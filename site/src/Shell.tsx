/** The frame of the submit page and the owner's page: the price page's header and footer, around their own content. */
import type { ReactNode } from "react";
import { Lockup, PoweredBy } from "./Brand";
import { formatWhole, localizeDigits } from "./format";
import { HOME, LICENSE, PERFORMANCE, PRICES, REPO, REPORTS, SUBMIT, docs } from "./links";
import { useT, type Key } from "./strings";
import { decimal, say, type Plan, type SheetIssue } from "./submissions";

export function Shell({ current, children }: { current?: "submit" | "performance" | "reports"; children: ReactNode }) {
  const { t, lang, setLang } = useT();
  return (
    <div className="lp" id="top">
      <header className="lp-nav">
        <a href={HOME} className="brand brand-link" aria-label={t("appName")}>
          <Lockup large />
        </a>
        <nav className="lp-links" aria-label={lang === "fa" ? "صفحه‌ها" : "Pages"}>
          <a href={PRICES}>{t("prNav")}</a>
          <a href={PERFORMANCE} aria-current={current === "performance" ? "page" : undefined}>
            {t("pfNav")}
            {current === "performance" && <span className="nav-ink" aria-hidden />}
          </a>
          <a href={REPORTS} aria-current={current === "reports" ? "page" : undefined}>
            {t("rpNav")}
            {current === "reports" && <span className="nav-ink" aria-hidden />}
          </a>
          <a href={SUBMIT} aria-current={current === "submit" ? "page" : undefined}>
            {t("sbNav")}
            {current === "submit" && <span className="nav-ink" aria-hidden />}
          </a>
          <a href={HOME}>{t("prNavTool")}</a>
          <a href={docs(lang)}>{t("navDocs")}</a>
        </nav>
        <div className="lp-actions">
          <button type="button" className="btn btn-ghost" onClick={() => setLang(lang === "fa" ? "en" : "fa")} lang={lang === "fa" ? "en" : "fa"}>
            {lang === "fa" ? "EN" : "فا"}
          </button>
          <a className="btn btn-ghost" href={REPO}>
            GitHub
          </a>
        </div>
      </header>
      <main className="pr-main sb-main">{children}</main>
      <footer className="lp-footer">
        <span>{t("lpFooter")}</span>
        <a href={REPO}>GitHub</a>
        <a href={docs(lang)}>{t("navDocs")}</a>
        <a href={LICENSE}>{t("lpLicense")}</a>
        <span>© {localizeDigits("2026", lang)}</span>
        <PoweredBy />
      </footer>
    </div>
  );
}

/** A spreadsheet's plans as a table that scrolls inside its own box on a phone, with each row's problems under it. */
export function PlanTable({ plans, issues = [], caption }: { plans: Plan[]; issues?: SheetIssue[]; caption: string }) {
  const { t, lang } = useT();
  const n = (s: string | null) => (s ? decimal(s, lang) : "—");
  const byRow = new Map<number, SheetIssue[]>();
  for (const i of issues) if (i.row !== null) byRow.set(i.row, [...(byRow.get(i.row) ?? []), i]);
  // rows the service had problems with but couldn't make a plan of still get a line, so no problem goes unshown
  const planRows = new Set(plans.map((p) => p.row));
  const orphanRows = [...byRow.keys()].filter((r) => !planRows.has(r)).sort((a, b) => a - b);
  const COLS = 8;
  return (
    <div className="sb-table-wrap" tabIndex={0} role="region" aria-label={caption}>
      <table className="sb-table">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">{t("sbColRow")}</th>
            <th scope="col">{t("sbColName")}</th>
            <th scope="col">{t("sbColCpu")}</th>
            <th scope="col">{t("sbColRam")}</th>
            <th scope="col">{t("sbColDisk")}</th>
            <th scope="col">{t("sbColPrice")}</th>
            <th scope="col">{t("sbColTraffic")}</th>
            <th scope="col">{t("sbColDatacenter")}</th>
          </tr>
        </thead>
        <tbody>
          {[...plans.map((p) => ({ row: p.row, plan: p as Plan | null })), ...orphanRows.map((row) => ({ row, plan: null as Plan | null }))]
            .sort((a, b) => a.row - b.row)
            .map(({ row, plan: p }) => {
              const rowIssues = byRow.get(row) ?? [];
              if (!p)
                return (
                  <tr key={`o${row}`} className="sb-row-issues">
                    <td colSpan={COLS}>
                      <IssueList issues={rowIssues} row={row} />
                    </td>
                  </tr>
                );
              return [
                <tr key={`p${row}`} className={rowIssues.length ? "sb-row-bad" : undefined}>
                  <td className="num">{localizeDigits(String(row), lang)}</td>
                  <td className="sb-wrap">
                    <bdi>{p.name}</bdi>
                    {p.order_url && (
                      <>
                        {" "}
                        <a href={p.order_url} rel="noopener noreferrer nofollow" className="note" dir="ltr">
                          ↗
                        </a>
                      </>
                    )}
                  </td>
                  <td className="num">{n(p.vcpu)}</td>
                  <td className="num">{n(p.ram_gb)}</td>
                  <td className="num">
                    {n(p.disk_gb)}
                    {p.disk_type && <span className="note"> {p.disk_type.toUpperCase() === "NVME" ? "NVMe" : p.disk_type.toUpperCase()}</span>}
                  </td>
                  <td className="num">{formatWhole(p.monthly_toman, lang)}</td>
                  <td className="num">{p.traffic_gb ? formatWhole(p.traffic_gb, lang) : "—"}</td>
                  <td className="sb-wrap">{p.datacenter ? <bdi>{p.datacenter}</bdi> : "—"}</td>
                </tr>,
                rowIssues.length > 0 && (
                  <tr key={`i${row}`} className="sb-row-issues">
                    <td colSpan={COLS}>
                      <IssueList issues={rowIssues} />
                    </td>
                  </tr>
                ),
              ];
            })}
        </tbody>
      </table>
    </div>
  );
}

/** Problems as a list; `row` puts the row number before each, for a row the table has no plan line for. */
export function IssueList({ issues, className, row }: { issues: SheetIssue[]; className?: string; row?: number }) {
  const { t, lang } = useT();
  return (
    <ul className={["sb-issues", className ?? ""].filter(Boolean).join(" ")}>
      {issues.map((i, k) => (
        <li key={k}>
          {row !== undefined && <span className="note">{`${t("sbColRow")} ${localizeDigits(String(row), lang)}`} · </span>}
          {i.column && <span className="note">{columnLabel(i.column, t)}: </span>}
          {say(i, lang)}
        </li>
      ))}
    </ul>
  );
}

/** A spreadsheet column by the name the service gives it, in the reader's words. */
const COLUMNS: Record<string, Key> = {
  name: "sbColName",
  vcpu: "sbColCpu",
  ram_gb: "sbColRam",
  disk_gb: "sbColDisk",
  disk_type: "sbColDiskType",
  monthly_toman: "sbColPrice",
  traffic_gb: "sbColTraffic",
  datacenter: "sbColDatacenter",
  order_url: "sbColOrder",
};
const columnLabel = (column: string, t: (k: Key) => string) => (COLUMNS[column] ? t(COLUMNS[column]) : column);
