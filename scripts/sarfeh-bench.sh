#!/usr/bin/env bash
# Sarfeh's server test: CPU, memory, encryption, disk, CPU steal and network, measured the same way on every server, so
# results from different providers can be compared. Writes one JSON file per run; scripts/bench_summary.py combines a
# week of them. Method and policy: docs/performance-tests.md.
#
#   sudo ./sarfeh-bench.sh --install                    # install fio and sysbench if missing, then run every test
#   ./sarfeh-bench.sh --label arvancloud-2-4-50         # name the server in the results
#   ./sarfeh-bench.sh --only steal,latency,sites,dns    # a light run (no load, a few KB), every few minutes
#   ./sarfeh-bench.sh --quick                           # short tests, to check the script works (not for results)
#   ./sarfeh-bench.sh --dir /srv/data                   # test the disk under this folder (default: the current one)
#
# Tests: steal, cpu, memory, crypto, disk, latency, sites, dns, download, upload ("network" is the last five). A full
# run loads the server for about five minutes, writes a 1 GB file (deleted afterwards) and sends 25 MB out: run it on
# a server you rent for testing, or on your own when a slow few minutes don't matter, never on a busy production
# server. steal, latency, sites and dns put no load on the server and are safe anywhere.
set -euo pipefail

VERSION=2
OUT="./sarfeh-bench-results"
LABEL=""
ONLY="steal,cpu,memory,crypto,disk,latency,sites,dns,download,upload"
QUICK=0
INSTALL=0
QUIET=0
DIR="$PWD"

# Where latency is measured to: the networks a server in Iran serves, plus two outside. Checked from an Iranian
# server on 2 Dec 2026; edit the list if one stops answering. A target that doesn't answer is reported, not hidden.
LATENCY_TARGETS=(
  "TCI (DNS)|217.218.155.155"
  "Shatel (DNS)|85.15.1.14"
  "Shecan (DNS)|178.22.122.100"
  "Electro (DNS)|78.157.42.100"
  "Aparat|aparat.com"
  "Digikala|digikala.com"
  "Snapp|snapp.ir"
  "Cloudflare (outside Iran)|1.1.1.1"
  "Google (outside Iran)|8.8.8.8"
)
# Download speed, each source reported on its own: a provider's own mirror is naturally fast from its own servers.
DOWNLOADS=(
  "ArvanCloud mirror (Iran)|https://mirror.arvancloud.ir/ubuntu/ls-lR.gz"
  "IranServer mirror (Iran)|https://mirror.iranserver.com/ubuntu/ls-lR.gz"
  "Cloudflare (outside Iran)|https://speed.cloudflare.com/__down?bytes=50000000"
)
# Upload speed: 25 MB sent, stopped after the test time. Only outside Iran for now: no place inside takes uploads.
UPLOADS=(
  "Cloudflare (outside Iran)|https://speed.cloudflare.com/__up"
)
# Whether the services a deployment needs answer: small files only, a few KB each, with the status codes a working
# service gives (a registry asks for a login with 401). A 403 or 451 is the service refusing, as with sanctions; an
# address in 10.10.34.0/24 is Iran's filter page. Checked from three Iranian servers on 14 Dec 2026.
SITES=(
  "GitHub|https://github.com/robots.txt|200"
  "GitHub files (raw)|https://raw.githubusercontent.com/github/gitignore/main/Python.gitignore|200"
  "GitHub containers (ghcr.io)|https://ghcr.io/v2/|200,401"
  "Docker Hub|https://registry-1.docker.io/v2/|200,401"
  "PyPI (Python)|https://pypi.org/simple/six/|200"
  "npm (Node.js)|https://registry.npmjs.org/is-number/latest|200"
  "Go modules|https://proxy.golang.org/github.com/pkg/errors/@v/list|200"
  "Google|https://www.google.com/generate_204|204"
  "Ubuntu archive|http://archive.ubuntu.com/ubuntu/dists/noble/Release.gpg|200"
  "Let's Encrypt|https://acme-v02.api.letsencrypt.org/directory|200"
  "Hugging Face|https://huggingface.co/robots.txt|200"
)
AGENT="sarfeh-bench/$VERSION (+https://pendarsolutions.ir/sarfeh/performance/)"

usage() { sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }
say() { [ "$QUIET" = 1 ] || printf '%s\n' "$*" >&2; }
die() { printf 'sarfeh-bench: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT="$2"; shift 2 ;;
    --label) LABEL="$2"; shift 2 ;;
    --only) ONLY="$2"; shift 2 ;;
    --dir) DIR="$2"; shift 2 ;;
    --quick) QUICK=1; shift ;;
    --install) INSTALL=1; shift ;;
    --quiet) QUIET=1; shift ;;
    -h|--help) usage 0 ;;
    *) printf 'unknown option: %s\n\n' "$1" >&2; usage 1 ;;
  esac
done
wants() {
  case ",$ONLY," in *",$1,"*) return 0 ;; esac
  case "$1" in latency|sites|dns|download|upload) case ",$ONLY," in *",network,"*) return 0 ;; esac ;; esac
  return 1
}

if [ "$QUICK" = 1 ]; then T=5; SIZE=256M; PINGS=5; CS=1; UP=5000000; else T=20; SIZE=1G; PINGS=20; CS=3; UP=25000000; fi

# ------------------------------------------------------------------ tools
need=(python3 curl ping)
wants cpu || wants memory && need+=(sysbench)
wants disk && need+=(fio)
wants crypto && need+=(openssl)
missing=()
for tool in "${need[@]}"; do command -v "$tool" >/dev/null 2>&1 || missing+=("$tool"); done
if [ ${#missing[@]} -gt 0 ]; then
  [ "$INSTALL" = 1 ] || die "missing: ${missing[*]} (run with --install, as root, to install them)"
  [ "$(id -u)" = 0 ] || die "--install needs root"
  pkgs=$(printf '%s\n' "${missing[@]}" | sed 's/^ping$/iputils-ping/' | tr '\n' ' ')
  if command -v apt-get >/dev/null; then
    say "installing: $pkgs"; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $pkgs >/dev/null \
      || { apt-get update -qq >/dev/null && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $pkgs >/dev/null; }
  elif command -v dnf >/dev/null; then
    say "installing: $pkgs"; dnf install -y -q epel-release >/dev/null 2>&1 || true; dnf install -y -q $pkgs >/dev/null
  else
    die "install these yourself: $pkgs"
  fi
fi

WORK=$(mktemp -d "${TMPDIR:-/tmp}/sarfeh-bench.XXXXXX")
trap 'rm -rf "$WORK" "$DIR/sarfeh-bench.fio"' EXIT
STARTED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
mkdir -p "$OUT"

# the CPU line of /proc/stat; the share of time the host took away (steal) is worked out from two of them at the end
stat_cpu() { grep '^cpu ' /proc/stat; }
stat_cpu > "$WORK/stat_run_start"

# ------------------------------------------------------------------ steal at rest
if wants steal; then
  say "steal: watching the CPU at rest for $((T / 2)) seconds"
  stat_cpu > "$WORK/stat_idle_start"; sleep $((T / 2)); stat_cpu > "$WORK/stat_idle_end"
fi

# ------------------------------------------------------------------ CPU and memory
# The cores this machine may use. On a server that is nproc. In a container (a PaaS plan such as "2000m") nproc counts
# the host's cores while the plan's CPU limit (cgroup cpu.max, or cpu.cfs_quota_us on cgroup v1) allows fewer: all
# cores then means the limit, rounded up, so the test isn't hundreds of threads sharing two cores.
cores() {
  local n q p
  n=$(nproc)
  if [ -r /sys/fs/cgroup/cpu.max ]; then
    read -r q p < /sys/fs/cgroup/cpu.max
  elif [ -r /sys/fs/cgroup/cpu/cpu.cfs_quota_us ] && [ -r /sys/fs/cgroup/cpu/cpu.cfs_period_us ]; then
    q=$(cat /sys/fs/cgroup/cpu/cpu.cfs_quota_us); p=$(cat /sys/fs/cgroup/cpu/cpu.cfs_period_us)
  fi
  case "${q:-max}" in max|-1|"") ;; *)
    if [ "${p:-0}" -gt 0 ] && [ "$q" -gt 0 ]; then
      q=$(( (q + p - 1) / p )); [ "$q" -lt "$n" ] && n=$q
    fi ;;
  esac
  echo "$n"
}

if wants cpu; then
  CORES=$(cores)
  say "cpu: one core, then all $CORES cores, $T seconds each"
  sysbench cpu --cpu-max-prime=20000 --threads=1 --time=$T run > "$WORK/cpu1"
  # every second reported: a speed that drops in the middle of the work shows
  sysbench cpu --cpu-max-prime=20000 --threads="$CORES" --time=$T --report-interval=1 run > "$WORK/cpuN"
fi
if wants memory; then
  say "memory: reading and writing 1 MB blocks"
  sysbench memory --memory-block-size=1M --memory-total-size=100G --memory-oper=write --threads=1 --time=$((T / 2)) run > "$WORK/memw"
  sysbench memory --memory-block-size=1M --memory-total-size=100G --memory-oper=read --threads=1 --time=$((T / 2)) run > "$WORK/memr"
fi
if wants crypto; then
  # what every HTTPS site does, on one core: encrypting the traffic, and the signature each new connection needs
  say "crypto: encrypting data and signing new connections, $CS seconds each"
  openssl speed -evp aes-256-gcm -bytes 16384 -seconds $CS > "$WORK/aes" 2>/dev/null || true
  openssl speed -seconds $CS ecdsap256 > "$WORK/ecdsa" 2>/dev/null || true
  openssl version > "$WORK/openssl" 2>/dev/null || true
fi

# ------------------------------------------------------------------ disk
if wants disk; then
  # /tmp is in memory on many systems now: a disk test there would measure memory
  fs=$(df -PT "$DIR" | awk 'NR==2{print $2}')
  case "$fs" in
    tmpfs|ramfs|overlay) die "$DIR is on $fs, not the server's disk: choose a folder on the disk with --dir" ;;
  esac
  free_mb=$(df -Pm "$DIR" | awk 'NR==2{print $4}')
  need_mb=$([ "$SIZE" = 1G ] && echo 2048 || echo 512)
  [ "$free_mb" -ge "$need_mb" ] || die "not enough free space in $DIR for the disk test ($free_mb MB free, $need_mb MB needed)"
  engine=libaio; fio --enghelp=libaio >/dev/null 2>&1 || engine=psync
  f="$DIR/sarfeh-bench.fio"
  common=(--filename="$f" --size="$SIZE" --direct=1 --ioengine="$engine" --time_based --runtime="$T" --group_reporting
          --output-format=json --name=sarfeh)
  say "disk: random, sequential and mixed reads and writes, and the wait for a confirmed write, in $DIR"
  fio "${common[@]}" --rw=randread --bs=4k --iodepth=32 > "$WORK/disk_randread"
  fio "${common[@]}" --rw=randwrite --bs=4k --iodepth=32 > "$WORK/disk_randwrite"
  fio "${common[@]}" --rw=read --bs=1M --iodepth=8 > "$WORK/disk_seqread"
  fio "${common[@]}" --rw=write --bs=1M --iodepth=8 > "$WORK/disk_seqwrite"
  # a busy database: random reads and writes at once, seven reads to three writes
  fio "${common[@]}" --rw=randrw --rwmixread=70 --bs=4k --iodepth=16 > "$WORK/disk_mixed"
  # what a database waits for: a small write, confirmed on disk, one at a time
  fio "${common[@]}" --rw=write --bs=4k --iodepth=1 --fsync=1 --ioengine=psync > "$WORK/disk_fsync"
  rm -f "$f"
fi
stat_cpu > "$WORK/stat_run_end"

# ------------------------------------------------------------------ network
pinger=""
if wants latency; then
  say "network: latency to ${#LATENCY_TARGETS[@]} places, $PINGS pings each"
  for t in "${LATENCY_TARGETS[@]}"; do
    name=${t%%|*}; host=${t#*|}
    ( ping -n -c "$PINGS" -i 0.2 -W 2 -q "$host" 2>&1 || true ) | tr '\n' ' ' > "$WORK/ping.$(printf '%s' "$host" | tr -c 'a-zA-Z0-9.' _)"
    printf '%s|%s\n' "$name" "$host" >> "$WORK/ping.list"
  done &
  pinger=$!
fi
# while the pings run: they send little, and the downloads after them would crowd these small requests
if wants sites; then
  say "network: whether ${#SITES[@]} services a deployment needs answer"
  for s in "${SITES[@]}"; do
    name=${s%%|*}; rest=${s#*|}; url=${rest%|*}; okcodes=${rest##*|}
    rc=0
    r=$(curl -s -o /dev/null -A "$AGENT" --connect-timeout 5 --max-time 10 \
          -w '%{http_code};%{time_total};%{time_starttransfer};%{remote_ip}' "$url") || rc=$?
    printf '%s|%s|%s|%s;%s\n' "$name" "$url" "$okcodes" "${r:-000;0;0;}" "$rc" >> "$WORK/sites"
  done
fi
if wants dns; then
  say "network: how long the server's DNS takes to answer"
  # asked directly, not through a local cache (systemd-resolved): the resolver the server was given is what's measured
  python3 - > "$WORK/dns" <<'DNS'
import json, random, socket, statistics, struct, time

def nameservers(path):
    try:
        return [w[1] for w in (line.split() for line in open(path)) if len(w) > 1 and w[0] == "nameserver"]
    except OSError:
        return []

servers = nameservers("/etc/resolv.conf")
if not servers or all(s.startswith("127.") for s in servers):
    servers = nameservers("/run/systemd/resolve/resolv.conf") or servers

def ask(server, name):
    q = struct.pack(">HHHHHH", random.randrange(65536), 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0" + struct.pack(">HH", 1, 1)
    with socket.socket(socket.AF_INET6 if ":" in server else socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(2)
        start = time.perf_counter()
        try:
            s.sendto(q, (server, 53))
            while s.recv(4096)[:2] != q[:2]:
                pass
        except OSError:
            return None
        return round((time.perf_counter() - start) * 1000, 2)

def middle(values):
    answered = [v for v in values if v is not None]
    return statistics.median(answered) if answered else None

out = {"resolver": servers[0] if servers else None, "asked": 0, "unanswered": 0}
if servers:
    # a name the resolver almost surely knows already, and one it has never seen, so it must look it up
    popular = [ask(servers[0], "www.google.com") for _ in range(3)]
    new = [ask(servers[0], "sarfeh-%012x.google.com" % random.getrandbits(48)) for _ in range(3)]
    out.update(popular_name_ms=middle(popular), new_name_ms=middle(new), asked=6,
               unanswered=sum(v is None for v in popular + new))
print(json.dumps(out))
DNS
fi
if wants download; then
  say "network: download speed from ${#DOWNLOADS[@]} places"
  for d in "${DOWNLOADS[@]}"; do
    name=${d%%|*}; url=${d#*|}
    # stopped after $T seconds on purpose: what arrived in that time gives the speed
    rc=0
    r=$(curl -s -o /dev/null --max-time "$T" -w '%{http_code} %{size_download} %{time_total} %{speed_download}' "$url") \
      || rc=$?
    printf '%s|%s|%s %s\n' "$name" "$url" "${r:-000 0 0 0}" "$rc" >> "$WORK/downloads"
  done
fi
if wants upload; then
  say "network: upload speed to ${#UPLOADS[@]} place"
  head -c "$UP" /dev/zero > "$WORK/upload"
  for u in "${UPLOADS[@]}"; do
    name=${u%%|*}; url=${u#*|}
    rc=0
    # no "Expect: 100-continue": curl would wait for a go-ahead before sending, and time that wait as upload
    r=$(curl -s -o /dev/null -A "$AGENT" -H 'Expect:' --max-time "$T" \
          -w '%{http_code} %{size_upload} %{time_total} %{speed_upload}' --data-binary @"$WORK/upload" "$url") || rc=$?
    printf '%s|%s|%s %s\n' "$name" "$url" "${r:-000 0 0 0}" "$rc" >> "$WORK/uploads"
  done
  rm -f "$WORK/upload"
fi
[ -z "$pinger" ] || wait "$pinger"

# ------------------------------------------------------------------ the result
FINISHED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
file="$OUT/$(date -u +%Y%m%dT%H%M%SZ)${LABEL:+-$(printf "%s" "$LABEL" | tr -c 'a-zA-Z0-9._-' _)}.json"
CORES=$(cores) python3 - "$WORK" "$file" "$VERSION" "$LABEL" "$STARTED" "$FINISHED" "$QUICK" "$DIR" "$ONLY" <<'PY'
import json, os, platform, re, statistics, subprocess, sys
work, out, version, label, started, finished, quick, testdir = sys.argv[1:9]

def read(name):
    p = os.path.join(work, name)
    return open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else None

def num(pattern, text, cast=float):
    m = re.search(pattern, text or "")
    return cast(m.group(1)) if m else None

def cmd(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""

meminfo = open("/proc/meminfo").read()
cpuinfo = open("/proc/cpuinfo").read()

def memory_limit_mb():
    """A container's memory limit (cgroup v2 memory.max, or v1's limit), when it is below the machine's memory."""
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            v = open(path).read().strip()
        except OSError:
            continue
        if v.isdigit():
            return int(v) // (1024 * 1024)
    return None

machine_mb = num(r"MemTotal:\s+(\d+)", meminfo, int) // 1024
limit_mb = memory_limit_mb()
r = {
    "schema": 1, "script_version": int(version), "label": label or None, "quick": quick == "1",
    "started": started, "finished": finished,
    "server": {
        "cpu_model": num(r"model name\s*:\s*(.+)", cpuinfo, str),
        # the cores and memory this machine may use: a container's limits (sarfeh-bench.sh: cores) when lower
        "cpus": int(os.environ.get("CORES") or 0) or os.cpu_count(),
        "memory_mb": min(machine_mb, limit_mb) if limit_mb else machine_mb,
        "virtualization": cmd("systemd-detect-virt") or None,
        "kernel": platform.release(),
        "os": num(r'PRETTY_NAME="([^"]+)"', open("/etc/os-release").read(), str) if os.path.exists("/etc/os-release") else None,
        "test_dir_fs": cmd("df", "-PT", testdir).splitlines()[-1].split()[1] if cmd("df", "-PT", testdir) else None,
    },
}
def steal(a, b):
    """Percent of CPU time the host took away between two readings of /proc/stat's cpu line."""
    x, y = read(a), read(b)
    if not x or not y:
        return None
    x, y = [int(v) for v in x.split()[1:9]], [int(v) for v in y.split()[1:9]]
    total = sum(y) - sum(x)
    return round(100 * (y[7] - x[7]) / total, 2) if total > 0 else None

if "steal" in sys.argv[9].split(","):
    r["steal_percent"] = {"at_rest": steal("stat_idle_start", "stat_idle_end"),
                          "during_tests": steal("stat_run_start", "stat_run_end")}
if read("cpu1"):
    r["cpu"] = {"single_core_events_per_s": num(r"events per second:\s+([\d.]+)", read("cpu1")),
                "all_cores_events_per_s": num(r"events per second:\s+([\d.]+)", read("cpuN")),
                "threads": num(r"Number of threads:\s+(\d+)", read("cpuN"), int)}
    per_second = [float(x) for x in re.findall(r"^\[ *\d+s \].*?eps: ([\d.]+)", read("cpuN") or "", re.M)]
    # the first second is left out of the judgement: it includes starting the threads
    steady = per_second[1:] if len(per_second) > 2 else per_second
    usual = statistics.median(steady) if steady else 0
    r["cpu"]["all_cores_per_second"] = per_second
    r["cpu"]["all_cores_slowest_second_percent"] = round(100 * min(steady) / usual, 1) if usual else None
if read("aes") or read("ecdsa"):
    # (?im): OpenSSL 1.1 writes the cipher in lower case; num() takes no flags, so they go inline
    aes = num(r"(?im)^aes-256-gcm\s+([\d.]+)k", read("aes"))
    r["crypto"] = {"aes_256_gcm_mb_per_s": round(aes / 1000, 1) if aes else None,
                   "ecdsa_p256_signs_per_s": num(r"nistp256\)\s+[\d.]+s\s+[\d.]+s\s+([\d.]+)", read("ecdsa")),
                   "openssl": (read("openssl") or "").strip() or None}
if read("memw"):
    r["memory"] = {"write_mib_per_s": num(r"\(([\d.]+) MiB/sec\)", read("memw")),
                   "read_mib_per_s": num(r"\(([\d.]+) MiB/sec\)", read("memr"))}

def fio(name, side):
    raw = read(name)
    if not raw:
        return None
    j = json.loads(raw[raw.index("{"):])["jobs"][0][side]
    clat = j.get("clat_ns", {}).get("percentile", {})
    return {"iops": round(j["iops"], 1), "mb_per_s": round(j["bw_bytes"] / 1e6, 1),
            "latency_ms_median": round(clat.get("50.000000", 0) / 1e6, 3),
            "latency_ms_p99": round(clat.get("99.000000", 0) / 1e6, 3)}

if read("disk_randread"):
    r["disk"] = {"random_read_4k": fio("disk_randread", "read"), "random_write_4k": fio("disk_randwrite", "write"),
                 "sequential_read_1m": fio("disk_seqread", "read"), "sequential_write_1m": fio("disk_seqwrite", "write"),
                 "confirmed_write_4k": fio("disk_fsync", "write")}
    if read("disk_mixed"):
        rd, wr = fio("disk_mixed", "read"), fio("disk_mixed", "write")
        r["disk"]["mixed_70_30_4k"] = {"read_iops": rd["iops"], "write_iops": wr["iops"],
                                       "iops": round(rd["iops"] + wr["iops"], 1),
                                       "latency_ms_p99": max(rd["latency_ms_p99"], wr["latency_ms_p99"])}
    # with fsync, the wait that matters includes the sync, which fio reports apart
    raw = read("disk_fsync")
    sync = json.loads(raw[raw.index("{"):])["jobs"][0].get("sync", {}).get("lat_ns", {}).get("percentile", {})
    if sync:
        r["disk"]["confirmed_write_4k"]["sync_ms_p99"] = round(sync.get("99.000000", 0) / 1e6, 3)

if read("ping.list") or read("downloads") or read("sites") or read("uploads"):
    lat = []
    for row in (read("ping.list") or "").splitlines():
        name, host = row.split("|", 1)
        text = read("ping." + re.sub(r"[^a-zA-Z0-9.]", "_", host)) or ""
        m = re.search(r"= ([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+) ms", text)
        loss = num(r"([\d.]+)% packet loss", text)
        if re.search(r"operation not permitted|permission denied|socket: ", text, re.IGNORECASE):
            # this machine may not ping at all (a container without the raw-socket permission): not measured,
            # which is not the same as pings lost on the way
            lat.append({"name": name, "host": host, "answered": False, "not_permitted": True, "avg_ms": None,
                        "max_ms": None, "jitter_ms": None, "loss_percent": None})
            continue
        lat.append({"name": name, "host": host, "answered": bool(m),
                    "avg_ms": float(m.group(2)) if m else None, "max_ms": float(m.group(3)) if m else None,
                    "jitter_ms": float(m.group(4)) if m else None, "loss_percent": loss if loss is not None else 100.0})
    dl = []
    for row in (read("downloads") or "").splitlines():
        name, url, res = row.split("|", 2)
        code, size, secs, speed, rc = (res.split() + ["0"] * 5)[:5]
        # curl's 28 is the time limit: the download was cut short on purpose, and its speed still counts
        ok = code == "200" and rc in ("0", "28") and int(float(size)) > 1_000_000
        dl.append({"name": name, "url": url, "ok": ok, "megabits_per_s": round(float(speed) * 8 / 1e6, 1) if ok else None,
                   "bytes": int(float(size)), "seconds": round(float(secs), 1), "cut_short": rc == "28",
                   "error": None if ok else f"HTTP {code}, curl exit {rc}"})
    up = []
    for row in (read("uploads") or "").splitlines():
        name, url, res = row.split("|", 2)
        code, size, secs, speed, rc = (res.split() + ["0"] * 5)[:5]
        # cut short at the time limit (28), an upload has no answer yet: what was sent by then still gives the speed
        ok = (code == "200" and rc == "0" or rc == "28") and int(float(size)) > 1_000_000
        up.append({"name": name, "url": url, "ok": ok, "megabits_per_s": round(float(speed) * 8 / 1e6, 1) if ok else None,
                   "bytes": int(float(size)), "seconds": round(float(secs), 1), "cut_short": rc == "28",
                   "error": None if ok else f"HTTP {code}, curl exit {rc}"})
    sites = []
    for row in (read("sites") or "").splitlines():
        name, url, okcodes, res = row.split("|", 3)
        code, total, first_byte, ip, rc = (res.split(";") + [""] * 5)[:5]
        if ip.startswith("10.10.34."):
            status = "filtered"  # Iran's filter page
        elif rc != "0":
            status = "no_answer"  # no address, no connection, or no reply in time
        elif code in okcodes.split(","):
            status = "ok"
        elif code in ("403", "451"):
            status = "refused"  # the service itself said no, as with sanctions
        else:
            status = "error"
        sites.append({"name": name, "url": url, "status": status, "http_code": int(code or 0), "curl_exit": int(rc or 0),
                      "ms": round(float(total or 0) * 1000, 1) if status == "ok" else None,
                      "first_byte_ms": round(float(first_byte or 0) * 1000, 1) if status == "ok" else None,
                      "address": ip or None})
    # many unrelated services at one address: the server's DNS sends them to a proxy
    hosts_at = {}
    for x in sites:
        if x["address"]:
            hosts_at.setdefault(x["address"], set()).add(re.sub(r"^https?://([^/]+).*", r"\1", x["url"]))
    for x in sites:
        x["shared_address"] = bool(x["address"]) and len(hosts_at[x["address"]]) >= 4
    r["network"] = {"latency": lat, "download": dl, "upload": up, "sites": sites}
if read("dns"):
    r["dns"] = json.loads(read("dns"))

with open(out, "w", encoding="utf-8") as f:
    json.dump(r, f, ensure_ascii=False, indent=1)

def show(label, value, unit=""):
    if value is not None:
        print(f"  {label:<34} {value:>12,} {unit}" if isinstance(value, (int, float)) else f"  {label:<34} {value}")

print(f"\nSarfeh server test {r['label'] or ''}".rstrip() + f"  ({r['server']['cpus']} CPUs, {r['server']['memory_mb']:,} MB, {r['server']['cpu_model']})")
if "steal_percent" in r:
    show("CPU taken by the host, at rest", r["steal_percent"]["at_rest"], "%")
    show("CPU taken by the host, under load", r["steal_percent"]["during_tests"], "%")
if "cpu" in r:
    show("CPU, one core", r["cpu"]["single_core_events_per_s"], "events/s")
    show("CPU, all cores", r["cpu"]["all_cores_events_per_s"], "events/s")
if "cpu" in r:
    show("CPU, slowest second (of usual)", r["cpu"].get("all_cores_slowest_second_percent"), "%")
if "memory" in r:
    show("Memory write", r["memory"]["write_mib_per_s"], "MiB/s")
if "crypto" in r:
    show("Encryption (AES-256-GCM)", r["crypto"]["aes_256_gcm_mb_per_s"], "MB/s")
    show("Signatures (ECDSA P-256)", r["crypto"]["ecdsa_p256_signs_per_s"], "signs/s")
if "disk" in r:
    d = r["disk"]
    show("Disk random read (4k)", d["random_read_4k"]["iops"], "IOPS")
    show("Disk random write (4k)", d["random_write_4k"]["iops"], "IOPS")
    show("Disk sequential read", d["sequential_read_1m"]["mb_per_s"], "MB/s")
    show("Disk sequential write", d["sequential_write_1m"]["mb_per_s"], "MB/s")
    show("Confirmed write, slowest 1%", d["confirmed_write_4k"].get("sync_ms_p99") or d["confirmed_write_4k"]["latency_ms_p99"], "ms")
    if "mixed_70_30_4k" in d:
        show("Disk database-like mix (4k)", d["mixed_70_30_4k"]["iops"], "IOPS")
if "network" in r:
    for x in r["network"]["latency"]:
        show(f"Ping {x['name']}", x["avg_ms"] if x["answered"] else "no answer", "ms" if x["answered"] else "")
    for x in r["network"]["download"]:
        show(f"Download {x['name']}", x["megabits_per_s"] if x["ok"] else "failed", "Mbit/s" if x["ok"] else "")
    for x in r["network"]["upload"]:
        show(f"Upload {x['name']}", x["megabits_per_s"] if x["ok"] else "failed", "Mbit/s" if x["ok"] else "")
    for x in r["network"]["sites"]:
        show(x["name"], (f"{x['ms']:,.0f} ms" if x["status"] == "ok" else x["status"].replace("_", " "))
             + (f" (HTTP {x['http_code']})" if x["status"] in ("refused", "error") else "")
             + (", at a shared address (a proxy)" if x["shared_address"] else ""))
if "dns" in r:
    show("DNS, a popular name", r["dns"].get("popular_name_ms"), "ms")
    show("DNS, a new name", r["dns"].get("new_name_ms"), "ms")
print(f"\nsaved: {out}" + ("\n(quick run: shorter tests, only to check the script works)" if r["quick"] else ""))
PY
