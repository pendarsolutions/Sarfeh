/**
 * The reports of finished server tests, newest first. Each is read on Pendar's own site
 * (pendarsolutions.ir/reports/<slug>/, in the browser or as the PDF named here); this list is what
 * src/Reports.tsx shows, and a server on the performance page points at its report by `slug`
 * (deploy/sarfeh-site/performance-servers.json, `report`).
 *
 * Beside each report the page shows a note, as if written by hand about that test: what was found, in a few
 * words, on a piece of paper of its own kind (`note`). The covers of the reports all look alike; the notes must
 * not, so a report takes a paper its neighbours in the list do not have.
 *
 * A new report: add it here with its note. The summary and the note say only what the report itself says.
 */
type Words = readonly [fa: string, en: string];

/** One thing on a note, top to bottom. A line break in a text is kept. */
export type NoteLine =
  /** a provider's logo and name, printed; `said` is a few words written after it by pen */
  | { is: "name"; provider_id: string; name: Words; said?: Words }
  /** a line written by pen; `big` for the finding itself */
  | { is: "pen"; ink: "blue" | "red"; big?: true; text: Words }
  /** words quoted from someone, printed, and where they are from */
  | { is: "quote"; text: Words; from: Words }
  | { is: "rule" };

export interface Note {
  /** a yellow sticky note, a page torn from a lined notebook, or a notice taped up by its top corners */
  paper: "sticky" | "lined" | "taped";
  lines: readonly NoteLine[];
}

export interface Report {
  slug: string;
  /** the PDF's file name beside the report */
  pdf: string;
  /** the day it was published, as YYYY-MM-DD */
  published: string;
  pages: number;
  title: Words;
  summary: Words;
  note: Note;
  /** the servers it covers: the provider's id (for its logo) and name */
  servers: readonly { provider_id: string; name: Words }[];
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
    note: {
      paper: "sticky",
      lines: [
        { is: "name", provider_id: "parspack", name: ["پارس‌پک", "ParsPack"] },
        { is: "pen", ink: "blue", big: true, text: ["۲۷ روز،\nبدون قطعی", "27 days,\nno outage"] },
        { is: "pen", ink: "blue", text: ["دیسک: تند،\nنه همیشه یک‌جور", "Disk: fast,\nnot always the same"] },
      ],
    },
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
    note: {
      paper: "lined",
      lines: [
        { is: "name", provider_id: "arvancloud", name: ["ابر آروان", "ArvanCloud"] },
        { is: "pen", ink: "red", big: true, text: ["۲ قطعی شبکه", "2 outages"] },
        { is: "pen", ink: "blue", text: ["دیسک: هر بار همان\n۳۱۶ مگابایت بر ثانیه", "Disk: 316 MB/s,\nevery time"] },
      ],
    },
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
    note: {
      paper: "taped",
      lines: [
        { is: "name", provider_id: "hostiran", name: ["هاست‌ایران", "HostIran"] },
        {
          is: "quote",
          text: ["«... پهنای باند شما محدود شده است.»", "“... your bandwidth has been limited.”"],
          from: ["پیامک هاست‌ایران، وسط تست", "HostIran's text message, mid-test"],
        },
        { is: "rule" },
        { is: "name", provider_id: "liara", name: ["لیارا", "Liara"], said: ["تا آخر یک‌جور", "the same to the end"] },
      ],
    },
    servers: [
      { provider_id: "liara", name: ["لیارا", "Liara"] },
      { provider_id: "hostiran", name: ["هاست‌ایران", "HostIran"] },
    ],
  },
];
