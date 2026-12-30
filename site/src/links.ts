/** Where the site sends people. Change INSTALL_URL to this site's own /install.sh once it serves one. */
export const REPO = "https://github.com/pendarsolutions/Sarfeh";
export const RELEASES = `${REPO}/releases`;
export const LICENSE = `${REPO}/blob/main/LICENSE`;
export const INSTALL_URL = `${REPO}/releases/latest/download/install.sh`;
export const INSTALL_COMMAND = `curl -fsSL ${INSTALL_URL} | sudo bash`;

/** The site's own pages and files, wherever it is served from. */
const BASE = import.meta.env.BASE_URL;
export const HOME = BASE;
export const PRICES = `${BASE}prices/`;
/** a provider's logo tile, from public/logos/ (see Logo.tsx) */
export const providerLogo = (id: string) => `${BASE}logos/${id}.png`;
/** what Pendar's server tests measured (src/Performance.tsx), its data, and the rules for it */
export const PERFORMANCE = `${BASE}performance/`;
export const PERFORMANCE_JSON = `${BASE}performance.json`;
/** the reports of finished tests (src/Reports.tsx, src/report-list.ts): the list is here, each report is read on
 *  Pendar's own site, in the browser or as a PDF; a report's cover is in public/reports/ */
export const REPORTS = `${BASE}reports/`;
export const PENDAR_REPORTS = "https://pendarsolutions.ir/reports/";
export const report = (slug: string) => `${PENDAR_REPORTS}${slug}/`;
export const reportPdf = (slug: string, file: string) => `${PENDAR_REPORTS}${slug}/${file}`;
/** the owner's pages, behind the password: price submissions, and the visit counts deploy/sarfeh-site/stats.py writes */
export const ADMIN = `${BASE}admin/`;
export const ADMIN_VISITS = `${BASE}admin/visits/`;
/** who opened a page in the last minutes (stats.py --live), and its figures */
export const ADMIN_LIVE = `${BASE}admin/visits/live.html`;
export const ADMIN_LIVE_JSON = `${BASE}admin/visits/live.json`;
export const PRICES_JSON = `${BASE}prices.json`;
/** where providers put their prices (src/Submit.tsx), and the submit service behind it (docs/provider-submissions.md) */
export const SUBMIT = `${BASE}submit/`;
export const API = `${BASE}api/`;
export const CHANGES_JSON = `${BASE}changes.json`;
/** customers' experiences of providers, as the owner approved them (src/Experiences.tsx; the submit service writes it) */
export const EXPERIENCES_JSON = `${BASE}experiences.json`;
export const WRONG_PRICE = `${REPO}/issues/new?template=wrong-price.md`;
export const CPU_MODEL = `${REPO}/issues/new?template=cpu-model.md`;
/** the documentation (site/docs-site, built from the repository's docs/): Persian pages for the key guides */
export const DOCS = `${BASE}docs/`;
export const docs = (lang: "fa" | "en") => (lang === "fa" ? `${DOCS}fa/` : DOCS);
export const guide = (lang: "fa" | "en") => `${docs(lang)}installation.html`;
export const PRICING_MODEL = `${DOCS}pricing-model.html`;
export const PERFORMANCE_POLICY = (lang: "fa" | "en") => `${docs(lang)}performance-policy.html`;
export const CATALOG = `${REPO}/tree/main/data/seeds`;
/** Sarfeh's Telegram channel, where new prices and test results are posted */
export const TELEGRAM = "https://t.me/sarfeh_ir";
