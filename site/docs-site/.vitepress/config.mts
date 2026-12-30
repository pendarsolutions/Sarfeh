/**
 * The documentation at pendarsolutions.ir/sarfeh/docs/: the repository's docs/ folder, built with VitePress into the
 * site's dist/docs/ (npm run build runs it after the site). English pages are the guides as written in docs/; the key
 * pages also have a Persian version in docs/fa/. Internal notes (plans, the redesign record, how to release) stay in
 * the repository only.
 *
 * A link from a guide to anything that isn't a published page (code, CHANGELOG.md, a deploy README) opens it on
 * GitHub, so the same Markdown reads right both there and here.
 */
import { createHash } from "node:crypto";
import { writeFile } from "node:fs/promises";
import { join, posix } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, type DefaultTheme } from "vitepress";

const SITE = process.env.SITE_BASE ?? "/";
const BASE = `${SITE}docs/`;
/** VitePress's two inline head scripts (dark mode before the first paint; the Mac search shortcut), as files: the
 *  site's content policy allows no inline script. Collected while pages render, written when the build ends. */
const HEAD_SCRIPTS = new Map<string, string>();
const REPO = "https://github.com/pendarsolutions/Sarfeh";
/** in docs/ but not published: internal notes */
const INTERNAL = ["month-plan.md", "pendar-redesign.md", "pendar-redesign/**", "demo.md", "releasing.md", "performance-tests.md"];
const INTERNAL_PAGES = new Set(["month-plan.md", "pendar-redesign.md", "demo.md", "releasing.md", "performance-tests.md"]);
const RELEASES = ["v0.6.1", "v0.6.0", "v0.5.0", "v0.4.0", "v0.3.1", "v0.3.0", "v0.2.0"];

/** A guide's relative link to something that isn't a published page, as its address on GitHub. */
function onGitHub(href: string, page: string): string | null {
  if (/^([a-z]+:|#|\/)/i.test(href)) return null;
  const [path, hash] = href.split("#");
  if (!path) return null;
  const target = posix.normalize(posix.join("docs", posix.dirname(page), path));
  const inDocs = target.startsWith("docs/") && !target.startsWith("../");
  const doc = inDocs ? target.slice("docs/".length) : null;
  if (doc && doc.endsWith(".md") && !INTERNAL_PAGES.has(doc) && !doc.startsWith("pendar-redesign/")) return null;
  if (doc && /\.(png|jpe?g|svg|gif|webp)$/i.test(doc)) return null;
  const kind = path.endsWith("/") || !/\.[a-z0-9]+$/i.test(path) ? "tree" : "blob";
  return `${REPO}/${kind}/main/${target.replace(/^\.\.\//, "")}${hash ? `#${hash}` : ""}`;
}

const enSidebar: DefaultTheme.SidebarItem[] = [
  {
    text: "Get started",
    items: [
      { text: "Overview", link: "/" },
      { text: "Installation", link: "/installation" },
      { text: "Monitoring your servers", link: "/servers" },
      { text: "Runbook", link: "/runbook" },
    ],
  },
  {
    text: "Prices",
    items: [
      { text: "Reading the price page", link: "/price-page" },
      { text: "Pricing model", link: "/pricing-model" },
      { text: "Prices from the price service", link: "/price-service" },
      { text: "Price service API", link: "/price-service-api" },
      { text: "Submitting your prices", link: "/submitting-prices" },
      { text: "Performance test policy", link: "/performance-policy" },
    ],
  },
  {
    text: "How it works",
    items: [
      { text: "Architecture", link: "/architecture" },
      { text: "Provider adapters", link: "/provider-adapters" },
      { text: "Price submissions (server side)", link: "/provider-submissions" },
      { text: "Customers' experiences", link: "/customer-experiences" },
      { text: "AI safety", link: "/ai-safety" },
      { text: "The shared Bale bot", link: "/relay" },
    ],
  },
  {
    text: "Release notes",
    collapsed: true,
    items: RELEASES.map((v) => ({ text: v, link: `/releases/${v}` })),
  },
];

const faSidebar: DefaultTheme.SidebarItem[] = [
  {
    text: "شروع",
    items: [
      { text: "معرفی", link: "/fa/" },
      { text: "نصب", link: "/fa/installation" },
    ],
  },
  {
    text: "قیمت‌ها",
    items: [
      { text: "خواندن صفحه قیمت", link: "/fa/price-page" },
      { text: "ثبت قیمت برای ارائه‌دهنده‌ها", link: "/fa/submitting-prices" },
      { text: "تجربه‌ی مشتری‌ها", link: "/fa/customer-experiences" },
      { text: "سیاست تست عملکرد سرورها", link: "/fa/performance-policy" },
    ],
  },
  {
    text: "راهنمای کامل (انگلیسی)",
    items: [
      { text: "همه راهنماها", link: "/" },
      { text: "API سرویس قیمت", link: "/price-service-api" },
      { text: "مدل قیمت‌گذاری", link: "/pricing-model" },
    ],
  },
];

export default defineConfig({
  srcDir: "../../docs",
  outDir: "../dist/docs",
  base: BASE,
  srcExclude: INTERNAL,
  title: "Sarfeh",
  titleTemplate: ":title · Sarfeh docs",
  description: "How to install Sarfeh, read its price page, use its price service, and list your prices on it.",
  // the route-to-file map goes in a file of its own rather than an inline script: the site allows no inline script
  metaChunk: true,
  // the pages are in the repository's docs/, outside this folder, where no node_modules is: their imports of Vue go to
  // the site's (dedupe alone misses on Windows when a path's drive letter comes in another case)
  vite: {
    resolve: {
      alias: [{ find: /^vue(?=\/|$)/, replacement: fileURLToPath(new URL("../../node_modules/vue", import.meta.url)) }],
    },
  },
  head: [
    ["link", { rel: "icon", type: "image/svg+xml", href: `${SITE}favicon.svg` }],
    ["meta", { name: "theme-color", content: "#a5472a" }],
  ],
  transformHtml(html) {
    return html.replace(/<script id="(check-dark-mode|check-mac-os)">([\s\S]*?)<\/script>/g, (_all, id: string, body: string) => {
      const file = `assets/${id}.${createHash("sha256").update(body).digest("hex").slice(0, 8)}.js`;
      HEAD_SCRIPTS.set(file, body);
      return `<script src="${BASE}${file}"></script>`;
    });
  },
  async buildEnd(site) {
    await Promise.all([...HEAD_SCRIPTS].map(([file, body]) => writeFile(join(site.outDir, file), body)));
  },
  markdown: {
    config(md) {
      const open = md.renderer.rules.link_open ?? ((tokens, i, options, _env, self) => self.renderToken(tokens, i, options));
      md.renderer.rules.link_open = (tokens, i, options, env, self) => {
        const href = tokens[i].attrGet("href");
        const moved = href ? onGitHub(href, env.relativePath ?? "") : null;
        if (moved) tokens[i].attrSet("href", moved);
        return open(tokens, i, options, env, self);
      };
    },
  },
  themeConfig: {
    logo: { src: `${SITE}favicon.svg`, alt: "" },
    siteTitle: "Sarfeh docs",
    socialLinks: [{ icon: "github", link: REPO }],
    search: {
      provider: "local",
      options: {
        locales: {
          fa: {
            translations: {
              button: { buttonText: "جستجو", buttonAriaLabel: "جستجو" },
              modal: {
                displayDetails: "نمایش جزئیات",
                resetButtonTitle: "پاک کردن",
                backButtonTitle: "بستن",
                noResultsText: "چیزی پیدا نشد برای",
                footer: { selectText: "باز کردن", navigateText: "جابه‌جایی", closeText: "بستن" },
              },
            },
          },
        },
      },
    },
  },
  locales: {
    root: {
      label: "English",
      lang: "en",
      themeConfig: {
        nav: [
          { text: "Guides", link: "/installation", activeMatch: "^/(?!fa/)" },
          { text: "Price page", link: `https://pendarsolutions.ir/sarfeh/prices/`, target: "_self" },
          { text: "Submit prices", link: `https://pendarsolutions.ir/sarfeh/submit/`, target: "_self" },
        ],
        sidebar: enSidebar,
        editLink: { pattern: `${REPO}/edit/main/docs/:path`, text: "Edit this page on GitHub" },
        outline: { level: [2, 3], label: "On this page" },
      },
    },
    fa: {
      label: "فارسی",
      lang: "fa-IR",
      dir: "rtl",
      title: "صرفه",
      titleTemplate: ":title · راهنمای صرفه",
      description: "نصب صرفه، خواندن صفحه قیمت و ثبت قیمت برای ارائه‌دهنده‌ها.",
      themeConfig: {
        siteTitle: "راهنمای صرفه",
        nav: [
          { text: "راهنما", link: "/fa/installation", activeMatch: "^/fa/" },
          { text: "صفحه قیمت", link: `https://pendarsolutions.ir/sarfeh/prices/`, target: "_self" },
          { text: "ثبت قیمت", link: `https://pendarsolutions.ir/sarfeh/submit/`, target: "_self" },
        ],
        sidebar: faSidebar,
        editLink: { pattern: `${REPO}/edit/main/docs/:path`, text: "ویرایش این صفحه در GitHub" },
        outline: { level: [2, 3], label: "در این صفحه" },
        docFooter: { prev: "قبلی", next: "بعدی" },
        darkModeSwitchLabel: "حالت تیره",
        lightModeSwitchTitle: "حالت روشن",
        darkModeSwitchTitle: "حالت تیره",
        sidebarMenuLabel: "فهرست",
        returnToTopLabel: "بازگشت به بالا",
        langMenuLabel: "زبان",
        notFound: { title: "این صفحه پیدا نشد", quote: "", linkLabel: "رفتن به خانه راهنما", linkText: "خانه راهنما" },
      },
    },
  },
});
