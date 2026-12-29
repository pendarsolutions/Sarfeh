import { Fragment, type CSSProperties } from "react";
import { Lockup, PoweredBy } from "./Brand";
import { Icon } from "./Icon";
import { localizeDigits } from "./format";
import { LICENSE, PERFORMANCE, PRICES, RELEASES, REPO, REPORTS, SUBMIT, docs, guide } from "./links";
import { useReveal } from "./motion";
import { Story } from "./Story";
import { Terminal } from "./Terminal";
import { useT, type Key } from "./strings";

/** A few of the `sarfeh` commands an installation is run with (deploy/finops-agent). */
const MANAGE: [Key, string][] = [
  ["lpManage1", "sudo sarfeh status"],
  ["lpManage2", "sudo sarfeh config set SMTP_HOST=mail.example.ir"],
  ["lpManage3", "sudo sarfeh upgrade"],
  ["lpManage4", "sudo sarfeh doctor"],
];

/** An item's place in its group, for the stagger in site.css (one by one, in reading order). */
const at = (i: number) => ({ "--i": i }) as CSSProperties;

/** Each word in its own box, so a heading can arrive, or light up, word by word in reading order. */
function Words({ text, from = 0 }: { text: string; from?: number }) {
  return (
    <>
      {text.split(" ").map((w, i) => (
        <Fragment key={i}>
          {i > 0 ? " " : null}
          <span className="w" style={at(from + i)}>
            {w}
          </span>
        </Fragment>
      ))}
    </>
  );
}

/** The closing band's top edge: a course of bricks that rises as the band scrolls in. */
const EDGE = Array.from({ length: 16 }, (_, i) => i);

/** Command-line flags kept left to right inside Persian text, so `--registry-mirror` doesn't turn into `registry-mirror--`. */
function Flags({ text }: { text: string }) {
  return (
    <>
      {text.split(/(--[a-z-]+)/).map((part, i) =>
        part.startsWith("--") ? (
          <code key={i} dir="ltr">
            {part}
          </code>
        ) : (
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </>
  );
}

export function Landing() {
  const { t, lang, setLang } = useT();
  useReveal();

  return (
    <div className="lp lp-story" id="top" data-theme="dark">
      <header className="lp-nav">
        <a href="#top" className="brand brand-link" aria-label={t("appName")}>
          <Lockup large laid />
        </a>
        <nav className="lp-links" aria-label={lang === "fa" ? "بخش‌ها" : "Sections"}>
          <a href={PRICES}>{t("prNav")}</a>
          <a href={PERFORMANCE}>{t("pfNav")}</a>
          <a href={REPORTS}>{t("rpNav")}</a>
          <a href="#story">{t("lpNavHow")}</a>
          <a href="#install">{t("lpNavInstall")}</a>
          <a href={docs(lang)}>{t("navDocs")}</a>
        </nav>
        <div className="lp-actions">
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => setLang(lang === "fa" ? "en" : "fa")}
            lang={lang === "fa" ? "en" : "fa"}
          >
            {lang === "fa" ? "EN" : "فا"}
          </button>
          <a className="btn btn-ghost" href={REPO}>
            GitHub
          </a>
          <a className="btn" href="#install">
            {t("lpNavInstall")}
          </a>
        </div>
      </header>

      <Story />

      <section id="install" className="lp-section lp-install" data-reveal>
        <p className="lp-kicker reveal" style={at(0)}>
          {t("lpOwnKicker")}
        </p>
        <h2 className="reveal" style={at(0)}>
          {t("lpInstallTitle")}
        </h2>
        <p className="lp-lead reveal" style={at(1)}>
          {t("lpInstallBody")}
        </p>
        <div className="reveal" style={at(2)}>
          <Terminal />
        </div>
        <p className="muted reveal" style={at(3)}>
          <Flags text={t("lpInstallBlocked")} />
        </p>
        <h3 className="reveal" style={at(4)}>
          {t("lpManageTitle")}
        </h3>
        <ul className="lp-manage reveal" style={at(5)}>
          {MANAGE.map(([label, command]) => (
            <li key={command}>
              <code dir="ltr">
                <span className="tm-prompt">$ </span>
                {command}
              </code>
              <span>{t(label)}</span>
            </li>
          ))}
        </ul>
        <ul className="lp-install-links reveal" style={at(6)}>
          <li>
            <a href={guide(lang)}>
              {t("lpLinkGuide")} <Icon name="external" />
            </a>
          </li>
          <li>
            <a href={RELEASES}>
              {t("lpLinkReleases")} <Icon name="external" />
            </a>
          </li>
          <li>
            <a href={REPO}>
              {t("lpLinkSource")} <Icon name="external" />
            </a>
          </li>
        </ul>
      </section>

      <section className="lp-final" data-reveal>
        <div className="lp-edge" aria-hidden>
          {EDGE.map((i) => (
            <span key={i} style={at(i)} />
          ))}
        </div>
        <Lockup large laid />
        <h2 className="lp-statement">
          <Words text={t("lpFinalTitle")} />
        </h2>
        <p className="reveal" style={at(1)}>
          {t("lpFinalBody")}
        </p>
        <div className="lp-ctas reveal" style={at(2)}>
          <a className="btn btn-lg btn-primary" href="#install">
            {t("lpCtaInstall")}
          </a>
          <a className="btn btn-lg btn-on-inverse" href={REPO}>
            {t("lpCtaGithub")}
          </a>
        </div>
      </section>

      <footer className="lp-footer">
        <span>{t("lpFooter")}</span>
        <a href={REPO}>GitHub</a>
        <a href={guide(lang)}>{t("lpLinkGuide")}</a>
        <a href={docs(lang)}>{t("navDocs")}</a>
        <a href={SUBMIT}>{t("lpSubmitLink")}</a>
        <a href={LICENSE}>{t("lpLicense")}</a>
        <span>© {localizeDigits("2026", lang)}</span>
        <PoweredBy />
      </footer>
    </div>
  );
}
