/**
 * The public price page: one server size at every provider, from public/prices.json.
 *
 * That file is written by scripts/build_price_table.py from the price catalog (packages/pricing_engine/size_table.py),
 * and a test keeps it in step. This page only shows it: every amount, and even "4.8 times the cheapest", arrives
 * worked out, so nothing here does arithmetic on a price.
 */
import { useEffect, useMemo, useState } from "react";
import { Lockup, PoweredBy } from "./Brand";
import { ExperienceLink, ExperienceLinks, ExperiencesView, type ExperiencesFile } from "./Experiences";
import { Icon } from "./Icon";
import { ProviderLogo } from "./Logo";
import { formatWhole, localizeDigits } from "./format";
import type { Lang } from "./lang";
import { CATALOG, CHANGES_JSON, CPU_MODEL, EXPERIENCES_JSON, HOME, LICENSE, PERFORMANCE, PRICES, PRICES_JSON, PRICING_MODEL, REPO, REPORTS, SUBMIT, WRONG_PRICE, docs } from "./links";
import { at, transition, useReveal } from "./motion";
import { useT, type Key } from "./strings";

interface Offer {
  provider_id: string;
  kind: "plan" | "components" | "by_size";
  plan: string | null;
  plan_name: string | null;
  monthly_toman: string;
  vat_toman: string | null;
  times_cheapest: string;
  cpu: string;
  ram_gb: string;
  disk_gb: string;
  cpu_shared: boolean | null;
  /** ssd, hot_ssd, nvme, hdd, sas or hybrid (HDD + SSD) */
  disk_type: string | null;
  traffic: string;
  included_traffic_gb: string | null;
  /** which way an included quota counts: "upload" is traffic entering the server; older tables have none */
  included_traffic_direction?: string | null;
  /** traffic the other way is free, where the provider says so */
  outbound_traffic_free?: boolean | null;
  datacenter: string | null;
  /** the provider's own name for the cluster (its service level) the plan is on, in its own words; older tables have none */
  cluster?: string | null;
  /** the hardware generation, when the provider states it: G9, G8 */
  generation?: string | null;
  source_url: string | null;
  read_on: string | null;
  /** what a reader should know about the figure, by id; older tables have none */
  conditions?: Condition[];
  /** the CPU a user found on this plan: the newest report, if there is one */
  cpu_model?: { model: string; hidden: boolean; reported_on: string };
  /** set by the table when the row was read too long ago: how many days counts as old */
  old_after_days?: number;
}
interface Condition {
  id: string;
  toman?: string;
  days?: number;
  /** an ISO date, e.g. the day a provider stated its terms in writing */
  date?: string;
  /** a percentage, e.g. VAT charged only on request */
  percent?: string;
  /** which terms a provider stated in writing: traffic, ip, cpu, disk, datacenter, tax */
  topics?: string[];
  /** disk bought on top of the plan's own (plan_disk_gb), at the provider's stated price; `toman` is what it adds */
  gb?: string;
  plan_disk_gb?: string;
}
interface Missing {
  provider_id: string;
  reason: "starting_price_only" | "nothing_this_size" | "terms_not_stated";
  /** for terms_not_stated: which terms (traffic_policy, mostly) */
  terms?: string[];
}
interface Size {
  cpu: number;
  ram_gb: number;
  disk_gb: number;
  offers: Offer[];
  missing: Missing[];
}
interface Table {
  schema: number;
  catalog_date: string;
  providers: Record<string, { name_fa: string; name_en: string; website: string }>;
  sizes: Size[];
  /** container platforms (PaaS), apart from servers; older tables have none */
  paas?: Paas;
}
/** A container platform's app plan, as published: one app instance, monthly. */
interface PaasPlan {
  provider_id: string;
  plan: string;
  plan_name: string;
  monthly_toman: string;
  vat_toman: string | null;
  hourly_toman: string | null;
  cpu: string;
  ram_gb: string;
  /** disk that comes with the plan; "0" where disk is bought apart (Paas.disks) */
  disk_gb: string | null;
  network_mbps: number | null;
  /** not_charged | not_published */
  traffic: string;
  traffic_alert_gib: number | null;
  service_tier: string | null;
  source_url: string | null;
  read_on: string | null;
}
interface PaasDisk {
  provider_id: string;
  name_fa: string;
  region: string;
  region_fa: string | null;
  cluster: string | null;
  toman_per_gib_month: string;
  min_gib: number | null;
  max_gib: number | null;
  source_url: string | null;
  read_on: string | null;
}
interface Paas {
  providers: Record<string, { name_fa: string; name_en: string; website: string }>;
  plans: PaasPlan[];
  disks: PaasDisk[];
}
/** One row of a price change: what it is now, and under `was` what it was (only the parts that moved). */
interface ChangeRow {
  plan: string;
  toman: string | null;
  /** the price move as a whole percent, negative when it fell; worked out by the file */
  percent?: string;
  cpu_cores?: string;
  ram_gb?: string;
  storage_gb?: string;
  included_traffic_gb?: string;
  was?: Record<string, string | null>;
}
interface ChangeEvent {
  at: string;
  provider_id: string;
  since: string | null;
  /** read | file | provider (submitted by the provider itself) | added (a provider that joined the page) */
  source: string;
  /** the date the provider itself puts on its prices, if it states one */
  price_date?: string | null;
  /** before this event: the provider's previous change, or since when the prices it replaced were on record */
  previous?: string | null;
  previous_kind?: "change" | "first_record" | null;
  held_days?: number | null;
  counts: { changed: number; new: number; removed: number };
  /** which way the prices went, and by about how much, when they all went one way */
  direction: "up" | "down" | "mixed" | null;
  typical_percent: string | null;
  changed: ChangeRow[];
  new: ChangeRow[];
  removed: ChangeRow[];
}
interface Changes {
  providers: Record<string, { name_fa: string; name_en: string }>;
  events: ChangeEvent[];
}
type Want = { cpu: number | null; ram: number | null; disk: number | null };
type View = "prices" | "paas" | "changes" | "experiences";
/** How many rows of one event show before "show more". */
const ROWS_SHOWN = 6;
type SpecField = "cpu_cores" | "ram_gb" | "storage_gb" | "included_traffic_gb";
const SPEC_CHANGES: [SpecField, Key][] = [
  ["cpu_cores", "prChCpu"],
  ["ram_gb", "prChRam"],
  ["storage_gb", "prChDisk"],
  ["included_traffic_gb", "prChTraffic"],
];

const TRAFFIC: Record<string, Key> = {
  included_quota: "prTrafficQuota",
  fair_use: "prTrafficFair",
  unlimited: "prTrafficUnlimited",
  unlimited_rate_limited: "prTrafficLimited",
  metered: "prTrafficMetered",
  metered_download: "prTrafficMetered",
};
const DISK_TYPE: Record<string, string> = { ssd: "SSD", hot_ssd: "SSD", nvme: "NVMe", hdd: "HDD", sas: "SAS" };
/** a disk type that a Latin label alone doesn't explain, in the reader's language */
const DISK_TYPE_WORDS: Partial<Record<string, Key>> = { hybrid: "prDiskHybrid", ssd_or_nvme: "prDiskSsdOrNvme" };
const TOPIC_WORDS: Partial<Record<string, Key>> = {
  traffic: "prTopicTraffic", ip: "prTopicIp", cpu: "prTopicCpu", disk: "prTopicDisk", datacenter: "prTopicDatacenter", tax: "prTopicTax",
};
/** "a, b and c", in the reader's language; null if a topic is one this page doesn't know yet */
function topicList(topics: string[], t: (k: Key) => string): string | null {
  const words = topics.map((x) => TOPIC_WORDS[x]);
  if (!words.length || words.some((w) => !w)) return null;
  const said = words.map((w) => t(w as Key));
  return said.length === 1 ? said[0] : `${said.slice(0, -1).join(t("prListComma"))}${t("prListAnd")}${said[said.length - 1]}`;
}
/** A condition in the reader's language, or nothing for an id this page doesn't know yet. */
function conditionText(c: Condition, t: (k: Key) => string, lang: Lang): string | null {
  if (c.id === "ipv4_assumed") return t("prCondIpv4Assumed");
  if (c.id === "ipv4_included") return t("prCondIpv4Included");
  if (c.id === "traffic_not_stated") return t("prCondTrafficNotStated");
  if (c.id === "traffic_abuse_rate" && c.toman) return fill(t("prCondTrafficAbuse"), { amount: formatWhole(c.toman, lang) });
  if (c.id === "terms_by_provider" && c.date) {
    const listed = c.topics ? topicList(c.topics, t) : null;
    // the English sentence starts with the list: "IP, CPU, … terms as the provider stated them"
    const topics = listed && lang === "en" ? listed[0].toUpperCase() + listed.slice(1) : listed;
    return topics
      ? fill(t("prCondTermsTopics"), { topics, date: day(c.date, lang) })
      : fill(t("prCondTermsByProvider"), { date: day(c.date, lang) });
  }
  if (c.id === "vat_rate_not_stated") return t("prCondVatRateNotStated");
  if (c.id === "vat_on_request" && c.percent) return fill(t("prCondVatOnRequest"), { percent: localizeDigits(c.percent, lang) });
  if (c.id === "submitted_by_provider" && c.date) return fill(t("prCondSubmitted"), { date: day(c.date, lang) });
  if (c.id === "ipv4_priced" && c.toman) return fill(t("prCondIpv4Priced"), { amount: formatWhole(c.toman, lang) });
  if (c.id === "extra_disk" && c.gb && c.toman && c.plan_disk_gb) {
    return fill(t("prCondExtraDisk"), {
      amount: formatWhole(c.toman, lang), gb: localizeDigits(c.gb, lang), plan: localizeDigits(c.plan_disk_gb, lang),
    });
  }
  if (c.id === "thirty_day_plan") return t("prCondThirtyDay");
  if (c.id === "setup_fee" && c.days) return fill(t("prCondSetupFee"), { n: localizeDigits(String(c.days), lang) });
  return null;
}

const MISSING: Record<Missing["reason"], Key> = {
  starting_price_only: "prMissingStart",
  nothing_this_size: "prMissingSize",
  terms_not_stated: "prMissingTerms",
};

const uniq = (xs: number[]) => [...new Set(xs)].sort((a, b) => a - b);
const fill = (s: string, vars: Record<string, string>) => s.replace(/\{(\w+)\}/g, (_, k: string) => vars[k] ?? "");

/** A whole number from the address, so a comparison can be linked to: /prices/?cpu=4&ram=8&disk=100 */
function fromAddress(name: string): number | null {
  const v = Number(new URLSearchParams(window.location.search).get(name));
  return Number.isInteger(v) && v > 0 ? v : null;
}

/** The size in the table nearest to what was asked: a memory or disk the chosen vCPUs aren't sold with falls back. */
function settle(table: Table, want: Want): Size {
  const cpus = uniq(table.sizes.map((s) => s.cpu));
  const cpu = want.cpu !== null && cpus.includes(want.cpu) ? want.cpu : cpus.includes(2) ? 2 : cpus[0];
  const rams = uniq(table.sizes.filter((s) => s.cpu === cpu).map((s) => s.ram_gb));
  const ram = want.ram !== null && rams.includes(want.ram) ? want.ram : rams[Math.floor(rams.length / 2)];
  const disks = uniq(table.sizes.filter((s) => s.cpu === cpu && s.ram_gb === ram).map((s) => s.disk_gb));
  const disk = want.disk !== null && disks.includes(want.disk) ? want.disk : disks.includes(25) ? 25 : disks[0];
  return table.sizes.find((s) => s.cpu === cpu && s.ram_gb === ram && s.disk_gb === disk)!;
}

/** A date as its reader writes it: Solar Hijri in Persian. */
function day(iso: string, lang: Lang): string {
  const d = new Date(`${iso.slice(0, 10)}T12:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  const locale = lang === "fa" ? "fa-IR-u-ca-persian" : "en-GB";
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(d);
}

/** The day a moment fell on in Iran: a read at 03:15 in Tehran is still the evening before in UTC. */
function dayInIran(iso: string, lang: Lang): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const locale = lang === "fa" ? "fa-IR-u-ca-persian" : "en-GB";
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Tehran" }).format(d);
}

function host(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function Choice({ legend, name, options, value, onPick }: { legend: string; name: string; options: number[]; value: number; onPick: (v: number) => void }) {
  const { lang } = useT();
  return (
    <fieldset>
      <legend>{legend}</legend>
      <div className="pr-chips">
        {options.map((o) => (
          <label key={o} className="pr-chip">
            <input type="radio" name={name} value={o} checked={o === value} onChange={() => onPick(o)} />
            <span>{localizeDigits(String(o), lang)}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function OfferRow({ offer, rank, size, table }: { offer: Offer; rank: number; size: Size; table: Table }) {
  const { t, lang } = useT();
  const n = (digits: string) => localizeDigits(digits, lang);
  const provider = table.providers[offer.provider_id];
  const bigger = Number(offer.cpu) > size.cpu || Number(offer.ram_gb) > size.ram_gb || Number(offer.disk_gb) > size.disk_gb;
  const plan =
    offer.kind === "components" ? fill(t("prBuilt"), { cls: offer.plan ?? "" }) : offer.kind === "by_size" ? t("prBySize") : (offer.plan_name ?? offer.plan ?? "");
  // a type this page doesn't know yet leaves just the word "disk"
  const diskWords = offer.disk_type ? DISK_TYPE_WORDS[offer.disk_type] : undefined;
  const diskType = offer.disk_type ? (DISK_TYPE[offer.disk_type] ?? (diskWords && t(diskWords))) : undefined;
  // a quota of incoming traffic with free outgoing traffic says both, so it doesn't read like a cap on everything
  const inboundQuota = offer.traffic === "included_quota" && offer.included_traffic_direction === "upload";
  const trafficKey: Key = inboundQuota
    ? offer.outbound_traffic_free
      ? "prTrafficQuotaInOutFree"
      : "prTrafficQuotaIn"
    : (TRAFFIC[offer.traffic] ?? "prTrafficUnknown");
  const times = n(offer.times_cheapest).replace(".", lang === "fa" ? "٫" : ".");
  const conditions = (offer.conditions ?? []).map((c) => conditionText(c, t, lang)).filter((text): text is string => text !== null);
  return (
    <li className="pr-offer" style={at(rank - 1)}>
      <span className="pr-rank num" aria-hidden>
        {n(String(rank))}
      </span>
      <div className="pr-what">
        <h3 className="pr-name">
          <ProviderLogo id={offer.provider_id} size={26} />
          {lang === "fa" ? provider.name_fa : provider.name_en}
        </h3>
        <p className="pr-plan">
          <bdi>{plan}</bdi>
        </p>
        {/* each part in its own <bdi>, so a Latin unit never pulls a neighbouring Persian number out of place */}
        <p className="pr-specs">
          <bdi>
            {n(offer.cpu)} {t("prCores")}
          </bdi>
          <bdi>
            {n(offer.ram_gb)} {t("prGb")} {t("prMemory")}
          </bdi>
          <bdi>
            {n(offer.disk_gb)} {t("prGb")} {diskType ?? t("prDisk")}
          </bdi>
          {bigger && <span className="badge badge-info">{t("prBigger")}</span>}
        </p>
        <ul className="pr-terms">
          <li>{t(offer.cpu_shared === null ? "prCpuUnknown" : offer.cpu_shared ? "prCpuShared" : "prCpuDedicated")}</li>
          {offer.cpu_model && (
            <li className="pr-cpu-model">
              {offer.cpu_model.hidden
                ? fill(t("prCpuHidden"), { date: day(offer.cpu_model.reported_on, lang) })
                : fill(t("prCpuModel"), { model: `\u2068${offer.cpu_model.model}\u2069`, date: day(offer.cpu_model.reported_on, lang) })}
            </li>
          )}
          <li>{fill(t(trafficKey), { n: formatWhole(offer.included_traffic_gb ?? "", lang) })}</li>
          {offer.datacenter && (
            <li>
              {t("prDatacenter")}: <bdi>{offer.datacenter}</bdi>
            </li>
          )}
          {/* which of a provider's service levels the plan is on, so newer hardware next to another provider's older
              hardware says so; the cluster's name stays as the provider writes it, on the English page too. A no-break
              space keeps "generation" and "G9" on one line. */}
          {offer.cluster ? (
            <li className="pr-level">
              {t("prServiceLevel")}: <bdi>{offer.cluster}</bdi>
              {offer.generation && <> · {t("prGeneration")}{"\u00a0"}<bdi>{offer.generation}</bdi></>}
            </li>
          ) : (
            offer.generation && (
              <li className="pr-level">
                {t("prHardwareGeneration")}: <bdi>{offer.generation}</bdi>
              </li>
            )
          )}
        </ul>
        {conditions.length > 0 && (
          <ul className="pr-conditions">
            {conditions.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        )}
      </div>
      <div className="pr-cost">
        <strong className="pr-price">
          {formatWhole(offer.monthly_toman, lang)} <small>{t("prPerMonth")}</small>
        </strong>
        {offer.vat_toman && <span className="note">{fill(t("prVat"), { amount: formatWhole(offer.vat_toman, lang) })}</span>}
        {rank === 1 ? <span className="badge badge-good">{t("prCheapest")}</span> : <span className="note">{fill(t("prTimes"), { x: times })}</span>}
      </div>
      {offer.source_url && (
        <p className="pr-source">
          {t("prSource")}:{" "}
          <a href={offer.source_url} rel="noopener noreferrer" dir="ltr">
            {host(offer.source_url)}
          </a>
          {offer.read_on && <> · {fill(t("prReadOn"), { date: day(offer.read_on, lang) })}</>}
          {offer.old_after_days !== undefined && (
            <>
              {" "}
              <span className="badge badge-warn" title={fill(t("prOldTitle"), { n: localizeDigits(String(offer.old_after_days), lang) })}>
                {t("prOld")}
              </span>
            </>
          )}
        </p>
      )}
      <ExperienceLink id={offer.provider_id} />
    </li>
  );
}

function Comparison({ table }: { table: Table }) {
  const { t, lang } = useT();
  const [want, setWant] = useState<Want>(() => ({ cpu: fromAddress("cpu"), ram: fromAddress("ram"), disk: fromAddress("disk") }));
  // a list the visitor asked for always arrives row by row, even in a part a tab change brought in (site.css)
  const [picked, setPicked] = useState(false);
  const size = useMemo(() => settle(table, want), [table, want]);
  const cpus = useMemo(() => uniq(table.sizes.map((s) => s.cpu)), [table]);
  const rams = uniq(table.sizes.filter((s) => s.cpu === size.cpu).map((s) => s.ram_gb));
  const disks = uniq(table.sizes.filter((s) => s.cpu === size.cpu && s.ram_gb === size.ram_gb).map((s) => s.disk_gb));
  const n = (v: number) => localizeDigits(String(v), lang);

  // the address always names the comparison on screen, so copying it shares exactly this one
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    params.set("cpu", String(size.cpu));
    params.set("ram", String(size.ram_gb));
    params.set("disk", String(size.disk_gb));
    window.history.replaceState(null, "", `?${params}`);
  }, [size]);

  const pick = (part: Partial<Want>) => {
    setWant({ cpu: size.cpu, ram: size.ram_gb, disk: size.disk_gb, ...part });
    setPicked(true);
  };
  const name = (id: string) => (lang === "fa" ? table.providers[id].name_fa : table.providers[id].name_en);

  return (
    <>
      <form className="pr-picker" aria-label={t("prPickerLabel")} onSubmit={(e) => e.preventDefault()}>
        <Choice legend={t("prPickCpu")} name="cpu" options={cpus} value={size.cpu} onPick={(cpu) => pick({ cpu })} />
        <Choice legend={t("prPickRam")} name="ram" options={rams} value={size.ram_gb} onPick={(ram) => pick({ ram })} />
        <Choice legend={t("prPickDisk")} name="disk" options={disks} value={size.disk_gb} onPick={(disk) => pick({ disk })} />
      </form>

      <section className="pr-results" aria-live="polite">
        <h2>{fill(t("prResults"), { n: n(size.offers.length), cpu: n(size.cpu), ram: n(size.ram_gb), disk: n(size.disk_gb) })}</h2>
        {/* keyed by the size: another size is a new list, and its rows arrive one by one (site.css) */}
        <ol className="pr-offers" key={`${size.cpu}-${size.ram_gb}-${size.disk_gb}`} data-picked={picked || undefined}>
          {size.offers.map((o, i) => (
            <OfferRow key={o.provider_id} offer={o} rank={i + 1} size={size} table={table} />
          ))}
        </ol>
        <p className="note pr-scope">{t("prScope")}</p>
        {size.missing.length > 0 && (
          <div className="pr-missing">
            <h3>{t("prMissingTitle")}</h3>
            <ul>
              {size.missing.map((m) => (
                <li key={m.provider_id}>
                  <strong>{name(m.provider_id)}:</strong> {t(MISSING[m.reason])}
                </li>
              ))}
            </ul>
          </div>
        )}
        <p className="note pr-submit-link">
          <a href={SUBMIT}>{t("prSubmitLink")}</a>
        </p>
      </section>
    </>
  );
}

/** A size with a fraction in the reader's script: 0.25 -> ۰٫۲۵. */
function fraction(digits: string, lang: Lang): string {
  return localizeDigits(digits, lang).replace(".", lang === "fa" ? "٫" : ".");
}

function PaasRow({ plan, order, paas }: { plan: PaasPlan; order: number; paas: Paas }) {
  const { t, lang } = useT();
  const provider = paas.providers[plan.provider_id];
  const disk = plan.disk_gb === null ? null : Number(plan.disk_gb) > 0 ? fill(t("pzDiskIncluded"), { n: fraction(plan.disk_gb, lang) }) : t("pzDiskApart");
  const traffic =
    plan.traffic === "not_charged"
      ? plan.traffic_alert_gib !== null
        ? fill(t("pzTrafficAlert"), { n: formatWhole(String(plan.traffic_alert_gib), lang) })
        : t("pzTrafficFree")
      : t("prTrafficUnknown");
  return (
    <li className="pr-offer pz-plan" style={at(order)}>
      {/* the rank column stays empty: plans of one vCPU count differ in memory, so their order isn't a ranking */}
      <span className="pr-rank" aria-hidden />
      <div className="pr-what">
        <h3 className="pr-name">
          <ProviderLogo id={plan.provider_id} size={26} />
          {lang === "fa" ? provider.name_fa : provider.name_en}
        </h3>
        <p className="pr-plan">
          <bdi>{plan.plan_name}</bdi>
        </p>
        <p className="pr-specs">
          <bdi>
            {fraction(plan.cpu, lang)} {t("prCores")}
          </bdi>
          <bdi>
            {fraction(plan.ram_gb, lang)} {t("prGb")} {t("prMemory")}
          </bdi>
        </p>
        <ul className="pr-terms">
          {disk && <li>{disk}</li>}
          <li>{traffic}</li>
          {plan.network_mbps !== null && <li>{fill(t("pzNetwork"), { n: localizeDigits(String(plan.network_mbps), lang) })}</li>}
          {plan.service_tier === "basic" && <li className="pr-level">{t("pzTierBasic")}</li>}
        </ul>
      </div>
      <div className="pr-cost">
        <strong className="pr-price">
          {formatWhole(plan.monthly_toman, lang)} <small>{t("prPerMonth")}</small>
        </strong>
        {plan.vat_toman && <span className="note">{fill(t("prVat"), { amount: formatWhole(plan.vat_toman, lang) })}</span>}
        {plan.hourly_toman && <span className="note">{fill(t("pzHourly"), { amount: formatWhole(plan.hourly_toman, lang) })}</span>}
      </div>
      {plan.source_url && (
        <p className="pr-source">
          {t("prSource")}:{" "}
          <a href={plan.source_url} rel="noopener noreferrer" dir="ltr">
            {host(plan.source_url)}
          </a>
          {plan.read_on && <> · {fill(t("prReadOn"), { date: day(plan.read_on, lang) })}</>}
        </p>
      )}
    </li>
  );
}

/** Container platforms: grouped by CPU, never ranked against servers or across a size. */
function PaasView({ paas }: { paas: Paas }) {
  const { t, lang } = useT();
  const cpus = [...new Set(paas.plans.map((p) => p.cpu))];
  const name = (id: string) => (lang === "fa" ? paas.providers[id].name_fa : paas.providers[id].name_en);
  return (
    <section className="pr-results pz" aria-labelledby="pz-title">
      <h2 id="pz-title">{t("pzTitle")}</h2>
      <p className="pz-lead">{t("pzLead")}</p>
      {cpus.map((cpu) => (
        <div key={cpu} className="pz-group">
          <h3 className="pz-group-title">{fill(t("pzGroup"), { cpu: fraction(cpu, lang) })}</h3>
          <ol className="pr-offers" data-picked>
            {paas.plans
              .filter((p) => p.cpu === cpu)
              .map((p, i) => (
                <PaasRow key={`${p.provider_id}-${p.plan}`} plan={p} order={i} paas={paas} />
              ))}
          </ol>
        </div>
      ))}
      {paas.disks.length > 0 && (
        <div className="pz-disks">
          <h3 className="pz-group-title">{t("pzDisksTitle")}</h3>
          <div className="pz-table-wrap">
            <table className="pz-table">
              <thead>
                <tr>
                  <th scope="col">{t("pzColProvider")}</th>
                  <th scope="col">{t("pzColDisk")}</th>
                  <th scope="col">{t("pzColRegion")}</th>
                  <th scope="col">{t("pzColRate")}</th>
                  <th scope="col">{t("pzColSize")}</th>
                </tr>
              </thead>
              <tbody>
                {paas.disks.map((d) => (
                  <tr key={`${d.provider_id}-${d.cluster}-${d.name_fa}`}>
                    <td>{name(d.provider_id)}</td>
                    <td>
                      <bdi>{d.name_fa}</bdi>
                    </td>
                    <td>
                      {lang === "fa" ? (d.region_fa ?? d.region) : d.region}
                      {d.cluster && (
                        <>
                          {" · "}
                          <bdi>{d.cluster}</bdi>
                        </>
                      )}
                    </td>
                    <td className="num">{formatWhole(d.toman_per_gib_month, lang)}</td>
                    <td>
                      {d.min_gib !== null && d.max_gib !== null
                        ? fill(t("pzSizeRange"), { min: formatWhole(String(d.min_gib), lang), max: formatWhole(String(d.max_gib), lang) })
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <p className="note pr-scope">{t("pzScope")}</p>
    </section>
  );
}

/** The sizes of a plan that moved with its price, in words: "memory 32 to 16". */
function specText(row: ChangeRow, t: (k: Key) => string, lang: Lang): string {
  const was = row.was ?? {};
  const parts: string[] = [];
  for (const [field, label] of SPEC_CHANGES) {
    const old = was[field];
    const now = row[field];
    if (old && now) parts.push(fill(t("prChSpec"), { what: t(label), old: localizeDigits(old, lang), new: localizeDigits(now, lang) }));
  }
  return parts.join(lang === "fa" ? "، " : ", ");
}

/** "25% up" or "35% down" as a badge. Dearer gets the warning colour: it is bad news for whoever pays. */
function Move({ percent }: { percent?: string | null }) {
  const { t, lang } = useT();
  if (!percent) return null;
  const down = percent.startsWith("-");
  return <span className={`badge ${down ? "badge-good" : "badge-bad"}`}>{fill(t(down ? "prChDown" : "prChUp"), { p: localizeDigits(percent.replace("-", ""), lang) })}</span>;
}

/** One read of one provider that changed something: a line saying what happened, then the rows as a table. */
function EventCard({ e, changes, order }: { e: ChangeEvent; changes: Changes; order: number }) {
  const { t, lang } = useT();
  const [all, setAll] = useState(false);
  const n = (v: number) => localizeDigits(String(v), lang);
  const provider = changes.providers[e.provider_id];
  const rows = all ? e.changed : e.changed.slice(0, ROWS_SHOWN);
  const names = (list: ChangeRow[]) => list.map((r) => `\u2068${r.plan}\u2069`).join(lang === "fa" ? "، " : ", ");
  const listed = (count: number, list: ChangeRow[], allKey: Key, someKey: Key) =>
    count > list.length ? fill(t(someKey), { n: n(count), names: names(list) }) : fill(t(allKey), { names: names(list) });
  // what came before this change, so a change after two quiet months doesn't read like one day's news
  const before =
    e.previous && e.held_days != null
      ? fill(t(e.previous_kind === "change" ? "prChPrevChange" : "prChPrevFirst"), { date: day(e.previous, lang), n: n(e.held_days) })
      : null;
  const added = e.source === "added";
  const notes = [
    e.counts.new > 0 && listed(e.counts.new, e.new, added ? "prChJoinedAll" : "prChNewAll", added ? "prChJoinedList" : "prChNewList"),
    e.counts.removed > 0 && listed(e.counts.removed, e.removed, "prChRemovedAll", "prChRemovedList"),
    e.counts.changed > e.changed.length && fill(t("prChCut"), { n: n(e.counts.changed - e.changed.length) }),
    e.price_date && fill(t("prChPriceDate"), { date: day(e.price_date, lang) }),
    e.source === "file" && t("prChByHand"),
    e.source === "provider" && t("prChByProvider"),
  ].filter((x): x is string => Boolean(x));
  const headline =
    e.counts.changed > 0 &&
    fill(t(e.direction === "up" ? "prChHeadUp" : e.direction === "down" ? "prChHeadDown" : "prChHeadMixed"), { n: n(e.counts.changed) }) +
      (e.typical_percent ? `${lang === "fa" ? "،" : ","} ${fill(t("prChTypical"), { p: localizeDigits(e.typical_percent, lang) })}` : "");
  return (
    <li className="pr-event" style={at(order)}>
      <header className="pr-event-head">
        <h3>{provider ? (lang === "fa" ? provider.name_fa : provider.name_en) : e.provider_id}</h3>
        {headline && <span className={`badge ${e.direction === "up" ? "badge-bad" : e.direction === "down" ? "badge-good" : ""}`}>{headline}</span>}
        {added && <span className="badge">{t("prChJoined")}</span>}
        <small>{dayInIran(e.at, lang)}</small>
      </header>
      {before && <p className="pr-event-before">{before}</p>}
      {rows.length > 0 && (
        <ul className="pr-change-list">
          <li className="pr-change pr-change-head" aria-hidden>
            <span>{t("prChColPlan")}</span>
            <span className="pr-change-prices">
              <span>{t("prChColBefore")}</span>
              <span>{t("prChColAfter")}</span>
            </span>
            <span>{t("prChColChange")}</span>
          </li>
          {rows.map((row, i) => {
            const spec = specText(row, t, lang);
            const priced = Boolean(row.was?.toman && row.toman);
            return (
              <li
                key={`${row.plan}${i}`}
                className={i < ROWS_SHOWN ? "pr-change" : "pr-change is-extra"}
                style={i < ROWS_SHOWN ? undefined : at(i - ROWS_SHOWN)}
              >
                <span className="pr-change-plan">
                  <bdi>{row.plan}</bdi>
                  {(spec || !priced) && <small>{spec || t("prChOther")}</small>}
                </span>
                <span className="pr-change-prices">
                  <span className="pr-change-old">{priced ? formatWhole(row.was!.toman!, lang) : "—"}</span>
                  <span className="pr-change-new">
                    {row.toman ? formatWhole(row.toman, lang) : "—"}
                    {row.toman && <small className="pr-change-unit"> {t("prToman")}</small>}
                  </span>
                </span>
                <span className="pr-change-move">
                  <Move percent={row.percent} />
                </span>
              </li>
            );
          })}
        </ul>
      )}
      {e.changed.length > ROWS_SHOWN && (
        <button type="button" className="btn btn-ghost pr-more" onClick={() => setAll(!all)} aria-expanded={all}>
          {all ? t("prChShowLess") : fill(t("prChShowAll"), { n: n(e.changed.length - ROWS_SHOWN) })}
        </button>
      )}
      {notes.map((note) => (
        <p key={note} className="note">
          {note}
        </p>
      ))}
    </li>
  );
}

/** The record of price changes: every read that changed something, newest first, for all providers or one. */
function ChangesView({ changes }: { changes: Changes }) {
  const { t, lang } = useT();
  const [who, setWho] = useState<string | null>(null);
  const [picked, setPicked] = useState(false);
  const providers = [...new Set(changes.events.map((e) => e.provider_id))];
  const name = (id: string) => (changes.providers[id] ? (lang === "fa" ? changes.providers[id].name_fa : changes.providers[id].name_en) : id);
  return (
    <section className="pr-changes" id="changes">
      <p className="note">{t("prChLead")}</p>
      <div className="pr-chips" role="radiogroup" aria-label={t("prChFilter")}>
        {[null, ...providers].map((id) => (
          <label key={id ?? "all"} className="pr-chip">
            <input
              type="radio"
              name="provider"
              checked={who === id}
              onChange={() => {
                setWho(id);
                setPicked(true);
              }}
            />
            <span>{id === null ? t("prChAll") : name(id)}</span>
          </label>
        ))}
      </div>
      <ol className="pr-events" key={who ?? "all"} data-picked={picked || undefined}>
        {changes.events
          .filter((e) => who === null || e.provider_id === who)
          .map((e, i) => (
            <EventCard key={`${e.at}${e.provider_id}`} e={e} changes={changes} order={i} />
          ))}
      </ol>
      <p className="pr-links">
        <a href={CHANGES_JSON} download>
          {t("prChData")}
        </a>
      </p>
    </section>
  );
}

/** Which part of the page an address asks for: ?view=changes (or the #changes that older links carry), ?view=paas,
 *  ?view=experiences (with &provider=liara for one provider's). */
function viewFromAddress(): View {
  const v = new URLSearchParams(window.location.search).get("view");
  if (v === "experiences") return "experiences";
  return v === "changes" || window.location.hash === "#changes" ? "changes" : v === "paas" ? "paas" : "prices";
}
const VIEW_ORDER: View[] = ["prices", "paas", "changes", "experiences"];
const TAB_LABEL: Record<View, Key> = { prices: "prTabPrices", paas: "prTabPaas", changes: "prTabChanges", experiences: "xpTab" };
/** The address of the page with these parameters set (null takes one away), the rest kept. */
function addressWith(changes: Record<string, string | null>): string {
  const params = new URLSearchParams(window.location.search);
  for (const [k, v] of Object.entries(changes)) {
    if (v === null) params.delete(k);
    else params.set(k, v);
  }
  return `?${params}`;
}

export function Prices() {
  const { t, lang, setLang } = useT();
  const [table, setTable] = useState<Table | null>(null);
  const [failed, setFailed] = useState(false);
  const [changes, setChanges] = useState<Changes | null>(null);
  const [view, setView] = useState<View>(viewFromAddress);
  // customers' experiences: the approved ones, and the provider whose experiences are open
  const [experiences, setExperiences] = useState<ExperiencesFile | null>(null);
  const [about, setAbout] = useState<string | null>(() => new URLSearchParams(window.location.search).get("provider"));
  // after a tab change the new part moves in as a whole, so the rows inside it don't arrive one by one as well; and
  // where there are no view transitions, it says from which side, for site.css to bring it in from there
  const [switched, setSwitched] = useState(false);
  const [moved, setMoved] = useState<"fwd" | "back" | null>(null);
  // the sections under the list wait for it, so they rise as they scroll in rather than while it loads
  useReveal(table !== null || failed);
  // the tabs there is something to show in: the container platforms and the changes are extras, and the experiences
  // need the list of providers
  const views = VIEW_ORDER.filter(
    (v) => v === "prices" || (v === "paas" ? !!table?.paas?.plans.length : v === "changes" ? changes !== null : table !== null),
  );

  // the address names the part on screen, so a link to the changes opens the changes
  const show = (next: View) => {
    if (next === view) return;
    const dir = VIEW_ORDER.indexOf(next) > VIEW_ORDER.indexOf(view) ? "fwd" : "back";
    const change = () => {
      setView(next);
      setSwitched(true);
    };
    if (!transition("tab", dir, change)) {
      change();
      setMoved(dir);
    }
    window.history.replaceState(null, "", addressWith({ view: next === "prices" ? null : next, ...(next === "experiences" ? {} : { provider: null }) }));
  };
  const pickProvider = (id: string) => {
    setAbout(id);
    window.history.replaceState(null, "", addressWith({ view: "experiences", provider: id }));
  };
  const experienceLinks = useMemo(
    () => ({
      counts: Object.fromEntries(Object.entries(experiences?.providers ?? {}).map(([id, p]) => [id, p.count])),
      href: (id: string) => addressWith({ view: "experiences", provider: id }),
      open: (id: string) => {
        show("experiences");
        pickProvider(id);
        document.getElementById("top")?.scrollIntoView();
      },
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [experiences, view],
  );

  useEffect(() => {
    let live = true;
    fetch(PRICES_JSON)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((data: Table) => live && setTable(data))
      .catch(() => live && setFailed(true));
    // the record of changes is an extra: without it the page has no second tab
    fetch(CHANGES_JSON)
      .then((r) => (r.ok ? r.json() : null))
      .then((data: Changes | null) => live && data && data.events?.length > 0 && setChanges(data))
      .catch(() => undefined);
    // so are the experiences: without the file the tab still has its form
    fetch(EXPERIENCES_JSON, { cache: "no-cache" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data: ExperiencesFile | null) => live && data && typeof data.providers === "object" && setExperiences(data))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  return (
    <div className="lp" id="top">
      <header className="lp-nav">
        <a href={HOME} className="brand brand-link" aria-label={t("appName")}>
          <Lockup large />
        </a>
        <nav className="lp-links" aria-label={lang === "fa" ? "صفحه‌ها" : "Pages"}>
          <a href={PRICES} aria-current="page">
            {t("prNav")}
            <span className="nav-ink" aria-hidden />
          </a>
          <a href={PERFORMANCE}>{t("pfNav")}</a>
          <a href={REPORTS}>{t("rpNav")}</a>
          {/* the same links as the other pages' header (Shell.tsx), so only the mark moves from page to page */}
          <a href={SUBMIT}>{t("sbNav")}</a>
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

      <main className="pr-main">
        <div className="pr-head">
          <h1>{t("prTitle")}</h1>
          <p>{t("prLead")}</p>
          {table && <p className="note">{fill(t("prCatalogDate"), { date: day(table.catalog_date, lang) })}</p>}
        </div>

        {views.length > 1 && (
          <div className="pr-tabs" role="tablist" aria-label={t("prTabsLabel")}>
            {views.map((v) => (
              <button key={v} type="button" role="tab" className="pr-tab" aria-selected={view === v} onClick={() => show(v)}>
                {t(TAB_LABEL[v])}
                {view === v && <span className="pr-tab-ink" aria-hidden />}
              </button>
            ))}
          </div>
        )}

        {view === "changes" && changes ? (
          <div className="pr-panel" key="changes" data-dir={moved ?? undefined} data-switched={switched || undefined}>
            <ChangesView changes={changes} />
          </div>
        ) : view === "paas" && table?.paas?.plans.length ? (
          <div className="pr-panel" key="paas" data-dir={moved ?? undefined} data-switched={switched || undefined}>
            <PaasView paas={table.paas} />
          </div>
        ) : view === "experiences" && table ? (
          <div className="pr-panel" key="experiences" data-dir={moved ?? undefined} data-switched={switched || undefined}>
            <ExperiencesView providers={table.providers} data={experiences} picked={about} onPick={pickProvider} />
          </div>
        ) : table ? (
          <div className="pr-panel" key="prices" data-dir={moved ?? undefined} data-switched={switched || undefined}>
            <ExperienceLinks.Provider value={experienceLinks}>
              <Comparison table={table} />
            </ExperienceLinks.Provider>
          </div>
        ) : (
          <p role="status">{t(failed ? "prError" : "prLoading")}</p>
        )}

        <section className="pr-method" data-reveal>
          <h2 className="reveal" style={at(0)}>
            {t("prMethodTitle")}
          </h2>
          <ul className="reveal" style={at(1)}>
            {(["prMethod1", "prMethod2", "prMethod3", "prMethod4"] as Key[]).map((k) => (
              <li key={k}>{t(k)}</li>
            ))}
          </ul>
          <ul className="pr-links reveal" style={at(2)}>
            <li>
              <a href={WRONG_PRICE}>
                {t("prWrong")} <Icon name="external" />
              </a>
            </li>
            <li>
              <a href={CPU_MODEL}>
                {t("prCpuReport")} <Icon name="external" />
              </a>
            </li>
            <li>
              <a href={PRICES_JSON} download>
                {t("prData")}
              </a>
            </li>
            <li>
              <a href={CATALOG}>
                {t("prCatalog")} <Icon name="external" />
              </a>
            </li>
            <li>
              <a href={PRICING_MODEL}>
                {t("prHow")} <Icon name="external" />
              </a>
            </li>
          </ul>
        </section>

        <section className="pr-cta" data-reveal>
          <div className="reveal" style={at(0)}>
            <h2>{t("prCtaTitle")}</h2>
            <p>{t("prCtaBody")}</p>
          </div>
          <a className="btn btn-primary reveal" style={at(1)} href={HOME}>
            {t("prCtaButton")}
          </a>
        </section>
      </main>

      <footer className="lp-footer">
        <span>{t("lpFooter")}</span>
        <a href={REPO}>GitHub</a>
        <a href={SUBMIT}>{t("lpSubmitLink")}</a>
        <a href={docs(lang)}>{t("navDocs")}</a>
        <a href={LICENSE}>{t("lpLicense")}</a>
        <span>© {localizeDigits("2026", lang)}</span>
        <PoweredBy />
      </footer>
    </div>
  );
}
