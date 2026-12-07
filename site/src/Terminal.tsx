/**
 * The install command in a terminal that plays the installer's first run once it scrolls into view: the command is
 * typed, the installer's questions are answered, and the run ends on what the installer prints when it is done. The
 * lines are the installer's own (deploy/finops-agent: setup, take_price_token, summary), with an example domain and
 * without the version number; keep them in step when its wording changes. With reduced motion the whole run is shown.
 */
import { useEffect, useRef, useState } from "react";
import { Icon } from "./Icon";
import { INSTALL_COMMAND } from "./links";
import { useT } from "./strings";

type Line =
  | { kind: "cmd"; text: string }
  | { kind: "ask"; text: string; answer: string }
  | { kind: "say"; text: string; work?: number }
  | { kind: "ok" | "out"; text: string }
  | { kind: "blank" };

const RUN: Line[] = [
  { kind: "cmd", text: INSTALL_COMMAND },
  { kind: "say", text: "Setting up FinOps agent. Press Enter to take the suggestion in brackets." },
  {
    kind: "ask",
    text: "Domain name for the dashboard, or leave it empty to use this server's IP address (203.0.113.7): ",
    answer: "finops.example.ir",
  },
  { kind: "ask", text: "HTTPS port [443]: ", answer: "" },
  { kind: "ask", text: "Back up every night at 03:30, keeping the newest 14 (Y/n): ", answer: "" },
  { kind: "ask", text: "Send alerts and password-reset links by email (y/N): ", answer: "" },
  { kind: "ask", text: "Send alerts to a Bale chat (y/N): ", answer: "" },
  { kind: "ask", text: "Install now (Y/n): ", answer: "y" },
  { kind: "say", text: "Writing the settings to /opt/finops-agent/.env", work: 400 },
  { kind: "say", text: "Starting (the first start takes a minute or two)", work: 1500 },
  { kind: "say", text: "Prices: connected to Sarfeh's price service (see: sudo sarfeh prices)" },
  { kind: "blank" },
  { kind: "ok", text: "FinOps agent is running." },
  { kind: "blank" },
  { kind: "out", text: "  Open:      https://finops.example.ir" },
  { kind: "out", text: "  Next:      create the first account there. Sign-up closes after it; add everyone else from Settings." },
  { kind: "out", text: "  Manage:    sudo sarfeh status | config | logs | upgrade | doctor | help" },
];

/** When each line appears, and when its typed part (the command, or an answer) starts and ends, in ms from the start. */
const STEPS = (() => {
  let t = 400;
  return RUN.map((line) => {
    const at = t;
    let from = at;
    let to = at;
    if (line.kind === "cmd") {
      from = at + 250;
      to = from + line.text.length * 18;
      t = to + 500;
    } else if (line.kind === "ask") {
      from = at + 380;
      to = from + line.answer.length * 55;
      t = to + 280;
    } else if (line.kind === "say") {
      to = at + (line.work ?? 0);
      t = to + 280;
    } else {
      t = at + 90;
    }
    return { line, at, from, to };
  });
})();
const TOTAL = STEPS[STEPS.length - 1].to + 400;
const SPIN = "|/-\\";

function Cursor({ typing }: { typing: boolean }) {
  return <span className={typing ? "tm-cursor is-typing" : "tm-cursor"} />;
}

/** `text` up to `shown` characters, the cursor after it if it is here, and the rest kept in place but invisible. */
function Typed({ text, shown, cursor }: { text: string; shown: number; cursor: "typing" | "waiting" | null }) {
  return (
    <>
      <span>{text.slice(0, shown)}</span>
      {cursor && <Cursor typing={cursor === "typing"} />}
      <span className="tm-rest">{text.slice(shown)}</span>
    </>
  );
}

export function Terminal() {
  const { t } = useT();
  const root = useRef<HTMLDivElement>(null);
  const still = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const [now, setNow] = useState(still ? Infinity : -1);
  const [run, setRun] = useState(0);
  const [copied, setCopied] = useState(false);

  // start when the terminal is in view (and again on replay); one frame at a time until the run is over
  useEffect(() => {
    if (still || !root.current) return;
    let frame = 0;
    let start = 0;
    const tick = (ts: number) => {
      if (!start) start = ts;
      const e = ts - start;
      setNow(e);
      if (e < TOTAL) frame = requestAnimationFrame(tick);
    };
    const seen = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          seen.disconnect();
          frame = requestAnimationFrame(tick);
        }
      },
      { threshold: 0.35 },
    );
    seen.observe(root.current);
    return () => {
      seen.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [still, run]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(INSTALL_COMMAND);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      /* no clipboard (plain http, an old browser): the command is also in the text below the terminal */
    }
  };

  const done = now >= TOTAL;
  // the line the cursor is on: the last one that has appeared, while its typing or work is not over
  let active = -1;
  STEPS.forEach((s, i) => {
    if (s.at <= now) active = i;
  });

  return (
    <div className="tm" ref={root}>
      <div className="tm-bar">
        <span className="tm-lights" aria-hidden>
          <i />
          <i />
          <i />
        </span>
        <span className="tm-title" aria-hidden>
          you@server: ~
        </span>
        <span className="tm-tools">
          {!still && (
            <button
              type="button"
              className="tm-btn"
              onClick={() => {
                setNow(-1);
                setRun((r) => r + 1);
              }}
              aria-label={t("lpTermReplay")}
              title={t("lpTermReplay")}
            >
              <Icon name="refresh" />
            </button>
          )}
          <button type="button" className="tm-btn" onClick={copy}>
            <Icon name={copied ? "check" : "copy"} /> {copied ? t("copied") : t("lpTermCopy")}
          </button>
        </span>
      </div>
      <pre className="tm-screen" dir="ltr" aria-hidden>
        {STEPS.map((s, i) => {
          const { line } = s;
          const shown = s.at <= now;
          const here = i === active && !done;
          const chars = (text: string) =>
            now >= s.to ? text.length : now <= s.from ? 0 : Math.floor((text.length * (now - s.from)) / (s.to - s.from));
          const typing = now > s.from && now < s.to;
          return (
            <div key={i} className={`tm-line tm-${line.kind}`} style={shown ? undefined : { visibility: "hidden" }}>
              {line.kind === "cmd" && (
                <>
                  <span className="tm-prompt">~$ </span>
                  <Typed text={line.text} shown={chars(line.text)} cursor={here ? (typing ? "typing" : "waiting") : null} />
                </>
              )}
              {line.kind === "ask" && (
                <>
                  <span className="tm-ask">{line.text}</span>
                  <Typed text={line.answer} shown={chars(line.answer)} cursor={here ? (typing ? "typing" : "waiting") : null} />
                </>
              )}
              {line.kind === "say" && (
                <>
                  <span className="tm-arrow">==&gt;</span> {line.text}
                  {here && now < s.to && <span className="tm-spin"> {SPIN[Math.floor(now / 110) % SPIN.length]}</span>}
                </>
              )}
              {(line.kind === "ok" || line.kind === "out") && line.text}
              {line.kind === "blank" && "\u00a0"}
            </div>
          );
        })}
        <div className="tm-line" style={done ? undefined : { visibility: "hidden" }}>
          <span className="tm-prompt">~$ </span>
          <Cursor typing={false} />
        </div>
      </pre>
      <p className="sr-only">
        {t("lpInstallCommandLabel")}: <code>{INSTALL_COMMAND}</code>
      </p>
    </div>
  );
}
