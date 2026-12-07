import { Fragment, useRef, useState, type CSSProperties } from "react";
import { Lockup, PoweredBy } from "./Brand";
import { Icon, type IconName } from "./Icon";
import { localizeDigits } from "./format";
import { INSTALL_COMMAND, LICENSE, PERFORMANCE, PRICES, RELEASES, REPO, SUBMIT, docs, guide } from "./links";
import { PriceWall, PricesDate, usePrices } from "./PriceWall";
import { useReveal } from "./motion";
import { useT, type Key } from "./strings";

/** What Sarfeh publishes, under the hero: each a page of its own. */
const LIVE: [IconName, Key, Key, string][] = [
  ["table", "lpLive1T", "lpLive1B", PRICES],
  ["trend", "lpLive2T", "lpLive2B", `${PRICES}?view=changes`],
  ["bolt", "lpLive3T", "lpLive3B", PERFORMANCE],
];

const STEPS: [Key, Key][] = [
  ["lpStep1T", "lpStep1B"],
  ["lpStep2T", "lpStep2B"],
  ["lpStep3T", "lpStep3B"],
  ["lpStep4T", "lpStep4B"],
  ["lpStep5T", "lpStep5B"],
];

const FEATURES: [IconName, Key, Key][] = [
  ["check", "lpF1T", "lpF1B"],
  ["rank", "lpF2T", "lpF2B"],
  ["file", "lpF3T", "lpF3B"],
  ["clock", "lpF4T", "lpF4B"],
  ["chat", "lpF5T", "lpF5B"],
  ["globe", "lpF6T", "lpF6B"],
];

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

/** The closing band's top edge: a course of bricks that rises as the band scrolls in. */
const EDGE = Array.from({ length: 16 }, (_, i) => i);

/** A command to copy. Without clipboard access (plain http, an old browser) it selects the text instead. */
function Command({ text, label }: { text: string; label: string }) {
  const { t } = useT();
  const [done, setDone] = useState(false);
  const code = useRef<HTMLElement>(null);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      window.setTimeout(() => setDone(false), 2000);
    } catch {
      const sel = window.getSelection();
      if (code.current && sel) {
        sel.selectAllChildren(code.current);
      }
    }
  };
  return (
    <div className="lp-command">
      <code ref={code} dir="ltr" aria-label={label}>
        {text}
      </code>
      <button type="button" className="btn btn-sm" onClick={copy}>
        <Icon name={done ? "check" : "copy"} className={done ? "icon-drawn" : undefined} /> {done ? t("copied") : t("copy")}
      </button>
    </div>
  );
}

export function Landing() {
  const { t, lang, setLang } = useT();
  useReveal();
  const prices = usePrices();

  return (
    <div className="lp" id="top">
      <header className="lp-nav">
        <a href="#top" className="brand brand-link" aria-label={t("appName")}>
          <Lockup large laid />
        </a>
        <nav className="lp-links" aria-label={lang === "fa" ? "بخش‌ها" : "Sections"}>
          <a href={PRICES}>{t("prNav")}</a>
          <a href={PERFORMANCE}>{t("pfNav")}</a>
          <a href="#how">{t("lpNavHow")}</a>
          <a href="#features">{t("lpNavFeatures")}</a>
          <a href="#install">{t("lpNavInstall")}</a>
          <a href="#trust">{t("lpNavTrust")}</a>
          <a href={docs(lang)}>{t("navDocs")}</a>
        </nav>
        <div className="lp-actions">
          <button type="button" className="btn btn-ghost" onClick={() => setLang(lang === "fa" ? "en" : "fa")} lang={lang === "fa" ? "en" : "fa"}>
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

      <section className="lp-hero">
        <div className="lp-hero-copy">
          <PricesDate data={prices.data} />
          <h1>
            <Words text={t("lpHeroQ1")} />{" "}
            <span className="lp-accent">
              <Words text={t("lpHeroQ2")} from={t("lpHeroQ1").split(" ").length} />
            </span>
          </h1>
          <p className="lp-sub hero-in" style={at(0)}>
            {t("lpHeroSub")}
          </p>
          <div className="lp-ctas hero-in" style={at(1)}>
            <a className="btn btn-primary btn-lg" href={PRICES}>
              {t("lpCtaPrices")} <Icon name="arrow-forward" />
            </a>
            <a className="btn btn-lg" href={PERFORMANCE}>
              {t("lpCtaPerf")}
            </a>
          </div>
          <a className="lp-own hero-in" style={at(2)} href="#install">
            {t("lpCtaOwn")}
          </a>
        </div>
        <PriceWall data={prices.data} failed={prices.failed} />
      </section>

      <section className="lp-live" aria-labelledby="lp-live-title" data-reveal>
        <h2 id="lp-live-title" className="sr-only">
          {t("lpLiveTitle")}
        </h2>
        {LIVE.map(([icon, title, body, href], i) => (
          <a key={title} className="lp-live-item reveal" style={at(i)} href={href}>
            <span className="lp-icon">
              <Icon name={icon} />
            </span>
            <h3>
              {t(title)} <Icon name="arrow-forward" />
            </h3>
            <p>{t(body)}</p>
          </a>
        ))}
      </section>

      <section id="how" className="lp-section" data-reveal>
        <p className="lp-kicker reveal" style={at(0)}>
          {t("lpOwnKicker")}
        </p>
        <h2 className="reveal" style={at(0)}>
          {t("lpHowTitle")}
        </h2>
        <ol className="lp-steps">
          {STEPS.map(([title, body], i) => (
            <li key={title} className="reveal" style={at(i + 1)}>
              <span className="lp-step-n">{localizeDigits(String(i + 1), lang)}</span>
              <h3>{t(title)}</h3>
              <p>{t(body)}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="features" className="lp-section" data-reveal>
        <h2 className="reveal" style={at(0)}>
          {t("lpFeatTitle")}
        </h2>
        <div className="lp-features">
          {FEATURES.map(([icon, title, body], i) => (
            <article key={title} className="lp-feature reveal" style={at(i + 1)}>
              <span className="lp-icon">
                <Icon name={icon} />
              </span>
              <h3>{t(title)}</h3>
              <p>{t(body)}</p>
            </article>
          ))}
        </div>
      </section>

      <section id="install" className="lp-section lp-install" data-reveal>
        <h2 className="reveal" style={at(0)}>
          {t("lpInstallTitle")}
        </h2>
        <p className="lp-lead reveal" style={at(1)}>
          {t("lpInstallBody")}
        </p>
        <div className="reveal" style={at(2)}>
          <Command text={INSTALL_COMMAND} label={t("lpInstallCommandLabel")} />
        </div>
        <p className="muted reveal" style={at(3)}>
          <Flags text={t("lpInstallBlocked")} />
        </p>
        <h3 className="reveal" style={at(4)}>
          {t("lpManageTitle")}
        </h3>
        <dl className="lp-manage reveal" style={at(5)}>
          {MANAGE.map(([label, command]) => (
            <div key={command}>
              <dt>{t(label)}</dt>
              <dd>
                <code dir="ltr">{command}</code>
              </dd>
            </div>
          ))}
        </dl>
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

      <section id="trust" className="lp-section lp-trust" data-reveal>
        <h2 className="reveal" style={at(0)}>
          {t("lpTrustTitle")}
        </h2>
        <ul>
          {(["lpT1", "lpT2", "lpT3", "lpT4"] as Key[]).map((k, i) => (
            <li key={k} className="reveal" style={at(i + 1)}>
              <Icon name="ban" className="lp-x" />
              {t(k)}
            </li>
          ))}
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
