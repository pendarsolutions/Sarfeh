/**
 * The reports of finished server tests, newest first. Each is read on Pendar's own site
 * (pendarsolutions.ir/reports/<slug>/, in the browser or as the PDF named here); this list is what
 * src/Reports.tsx shows, and a server on the performance page points at its report by `slug`
 * (deploy/sarfeh-site/performance-servers.json, `report`).
 *
 * A new report: add it here, and put its first page in public/reports/<slug>.png (794 x 1123, the A4 cover).
 * The summary says only what the report itself says.
 */
export interface Report {
  slug: string;
  /** the PDF's file name beside the report */
  pdf: string;
  /** the day it was published, as YYYY-MM-DD */
  published: string;
  pages: number;
  title: readonly [fa: string, en: string];
  summary: readonly [fa: string, en: string];
  /** the servers it covers: the provider's id (for its logo) and name */
  servers: readonly { provider_id: string; name: readonly [fa: string, en: string] }[];
}

export const REPORT_LIST: readonly Report[] = [
  {
    slug: "parspack-server-test",
    pdf: "Pendar-server-performance-report-ParsPack.pdf",
    published: "2026-12-29",
    pages: 9,
    title: ["تست عملکرد سرور پارس‌پک", "ParsPack server test"],
    summary: [
      "سرور کاری خود پندار، ۲۱۸ اجرای کامل و ۴٬۱۲۲ بررسی در ۲۷ روز. شبکه‌اش یک بار هم قطع نشد و پردازنده‌اش یکنواخت ماند. دیسکش در میانه ۵٬۲۵۰ مگابایت بر ثانیه خواند، ولی در ۱۶ اجرا به کمتر از ۸۰٪ آن رسید.",
      "Pendar's own working server, 218 full runs and 4,122 checks in 27 days. Its network never went down and its CPU stayed even. Its disk read 5,250 MB/s at the median, but in 16 runs fell below 80% of that.",
    ],
    servers: [{ provider_id: "parspack", name: ["پارس‌پک", "ParsPack"] }],
  },
  {
    slug: "arvancloud-server-test",
    pdf: "Pendar-server-performance-report-ArvanCloud.pdf",
    published: "2026-12-28",
    pages: 9,
    title: ["تست عملکرد سرور ابر آروان", "ArvanCloud server test"],
    summary: [
      "یک سرور، ۱۱۱ اجرای کامل در ۱۴ روز. دیسکش در هر اجرا همان ۳۱۶ مگابایت بر ثانیه را داد و پردازنده‌اش یکنواخت ماند. شبکه‌اش دو بار، روی هم حدود صد دقیقه، قطع شد.",
      "One server, 111 full runs in 14 days. Its disk gave the same 316 MB/s in every run and its CPU stayed even. Its network went down twice, about a hundred minutes in all.",
    ],
    servers: [{ provider_id: "arvancloud", name: ["ابر آروان", "ArvanCloud"] }],
  },
  {
    slug: "liara-hostiran-server-test",
    pdf: "Pendar-server-performance-report-Liara-HostIran.pdf",
    published: "2026-12-22",
    pages: 9,
    title: ["تست عملکرد سرورهای لیارا و هاست‌ایران", "Liara and HostIran server tests"],
    summary: [
      "دو سرور، ۱۶۲ اجرای کامل در ۱۳ روز. سرور لیارا تا آخر یک‌جور ماند. هاست‌ایران روز نهم سرورش را محدود کرد و پیامک داد که مصرف پهنای باندش از حد منصفانه گذشته است.",
      "Two servers, 162 full runs in 13 days. Liara's server stayed the same to the end. On the ninth day HostIran limited its server and sent a text message saying its bandwidth use had passed the fair-use limit.",
    ],
    servers: [
      { provider_id: "liara", name: ["لیارا", "Liara"] },
      { provider_id: "hostiran", name: ["هاست‌ایران", "HostIran"] },
    ],
  },
];
