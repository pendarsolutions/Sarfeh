import { fileURLToPath } from "node:url";
import { defineConfig, type Connect, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

// Pendar's design system as scripts/pull-pendar.sh generates it into the app (tokens, font, icons, logo), so the site
// and the app always match. If the site moves to its own repository, copy that folder and point this alias at it.
const pendar = fileURLToPath(new URL("../apps/web/src/pendar", import.meta.url));

const page = (path: string) => fileURLToPath(new URL(path, import.meta.url));

/** A page's folder without its last slash (/prices, /submit, /admin) goes to the page, as static hosts do for a
 *  folder. Left alone, Vite's own servers (npm run dev, npm run preview) answer it with the home page. */
const FOLDERS = new Set(["/prices", "/performance", "/reports", "/submit", "/admin"]);
const toFolder: Connect.NextHandleFunction = (req, res, next) => {
  const [path, query] = (req.url ?? "").split("?");
  if (!FOLDERS.has(path)) return next();
  res.writeHead(302, { Location: `${path}/${query ? `?${query}` : ""}` });
  res.end();
};
const pricesSlash: Plugin = {
  name: "folder-trailing-slash",
  configureServer: (server) => void server.middlewares.use(toFolder),
  configurePreviewServer: (server) => void server.middlewares.use(toFolder),
};

/** Each page's own script holds the first paint (blocking="render", which Vite drops from index.html), so a page is
 *  rendered whole before it is shown; src/mount.tsx says why. A script that fails to load releases it. */
const renderBlocking: Plugin = {
  name: "render-blocking-entry",
  apply: "build",
  transformIndexHtml: {
    order: "post",
    handler: (html) => html.replace(/<script type="module" crossorigin src=/g, '<script type="module" crossorigin blocking="render" src='),
  },
};

/** The submit service (apps/submit) in development: <base>api/... goes to it with that prefix taken off, as its routes
 *  are /preview, /submissions, /admin/... Point SUBMIT_API elsewhere if it runs on another port. */
const base = process.env.SITE_BASE ?? "/";
const apiPrefix = `${base}api`;
const apiProxy = {
  [apiPrefix]: {
    target: process.env.SUBMIT_API ?? "http://127.0.0.1:8000",
    changeOrigin: true,
    rewrite: (path: string) => path.slice(apiPrefix.length) || "/",
  },
};

export default defineConfig({
  // where the site is served: "/" by default, or a folder such as SITE_BASE=/sarfeh/ for pendarsolutions.ir/sarfeh/
  base,
  plugins: [react(), pricesSlash, renderBlocking],
  // the home page, the price comparison at /prices/, the test results at /performance/ and their reports at
  // /reports/, where providers submit prices at /submit/, and the owner's review of those at /admin/ (behind a
  // password on the server)
  build: {
    rollupOptions: {
      input: { home: page("index.html"), prices: page("prices/index.html"), performance: page("performance/index.html"), reports: page("reports/index.html"), submit: page("submit/index.html"), admin: page("admin/index.html") },
    },
  },
  resolve: { alias: { "@pendar": pendar } },
  server: { port: 5174, fs: { allow: [fileURLToPath(new URL("..", import.meta.url))] }, proxy: apiProxy },
  preview: { proxy: apiProxy },
});
