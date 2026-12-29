#!/usr/bin/env bash
# Refresh pendarsolutions.ir/sarfeh/performance/: fetch every test server's results (deploy/sarfeh-site/
# performance-servers.json, fetch_from), summarize them into performance.json, and publish it.
#
#   scripts/update_performance.sh [site-ssh-host]   from a laptop, at the repository root: builds here and copies
#                                                    the file to the site server (default ubuntu@159.195.110.103)
#   scripts/update_performance.sh --on-server        on the site server, as sarfeh-performance.timer runs it every
#                                                    hour: rewrites ~/sarfeh/www/performance.json
#
# On the site server each fetch_from is an SSH host in ~/.ssh/config whose key may only hand over the results
# (scripts/setup_bench_server.sh sets that up), and each server's last good results are kept in
# ~/sarfeh/state/bench/<host>, so a test server that can't be reached keeps its figures on the page.
# A finished test (finished: true) isn't read any more: its server is gone, and the results kept there are its
# figures for good. From a laptop those kept results are read from the site server.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT

if [ "${1:-}" = "--on-server" ]; then
  MODE=server; PY="$HOME/sarfeh/venv/bin/python"; CACHE="$HOME/sarfeh/state/bench"; OUT="$HOME/sarfeh/www/performance.json"
else
  MODE=laptop; SITE="${1:-ubuntu@159.195.110.103}"; CACHE="$work/cache"; OUT="$work/performance.json"
  PY="${PYTHON:-python3}"; [ -x .venv/Scripts/python.exe ] && PY=.venv/Scripts/python.exe; [ -x .venv/bin/python ] && PY=.venv/bin/python
fi
mkdir -p "$CACHE"

# each server's results come over SSH (fetch_from, a host in ~/.ssh/config), or for a test app on a container
# platform over HTTPS (fetch_url, the app's /results.tgz: deploy/paas-bench), optionally fetched by another host
# (fetch_via, an SSH host that runs curl) where the site server can't reach the address. A fetch_url server's
# results are kept under its label.
servers=$("$PY" -c 'import json
for s in json.load(open("deploy/sarfeh-site/performance-servers.json", encoding="utf-8"))["servers"]:
    print(s.get("fetch_from") or s["label"], s.get("fetch_url") or "-", s.get("fetch_via") or "-",
          "finished" if s.get("finished") else "running")')
hosts=$(printf '%s\n' "$servers" | awk '{print $1}' | tr '\n' ' ')
fetch() {  # host url via state: the results as a tar stream on stdout
  if [ "$4" = finished ]; then
    # from a laptop: what the site server keeps of a finished test. The name goes into a command on that server:
    # letters, digits and ._- only
    case "$1" in *[!A-Za-z0-9._-]*) echo "finished server: unexpected characters in its name" >&2; return 1;; esac
    ssh -o BatchMode=yes -o ConnectTimeout=20 "$SITE" "tar -C sarfeh/state/bench/$1 -czf - ."
  elif [ "$2" = - ]; then
    # a key that may only hand over the results ignores the command sent; a full login runs it. Both give the same.
    ssh -o BatchMode=yes -o ConnectTimeout=20 "$1" 'tar -C /var/lib/sarfeh-bench/results -czf - .'
  elif [ "$3" = - ]; then
    curl -fsS --max-time 120 "$2"
  else
    # the address goes into a command on the other host: letters, digits and ./:_- only
    case "$2" in https://*[!A-Za-z0-9./:_-]*) echo "fetch_url: unexpected characters" >&2; return 1;; https://?*) ;;
      *) echo "fetch_url: an https address only" >&2; return 1;; esac
    ssh -o BatchMode=yes -o ConnectTimeout=20 "$3" "curl -fsS --max-time 120 '$2'"
  fi
}
failed=0
while read -r host url via state; do
  [ -n "$host" ] || continue
  if [ "$state" = finished ] && [ "$MODE" = server ]; then
    if [ -d "$CACHE/$host" ]; then
      echo "$host: finished; $(find "$CACHE/$host" -maxdepth 1 -type f -name '*.json' | wc -l) results kept"
    else
      failed=1; echo "$host: finished, but its results aren't in $CACHE" >&2
    fi
    continue
  fi
  new="$work/new-$host"; mkdir -p "$new"
  if fetch "$host" "$url" "$via" "$state" < /dev/null \
       | tar -C "$new" --no-same-owner --no-same-permissions -xzf - 2>"$work/tar-$host.log" \
     && [ -n "$(find "$new" -maxdepth 1 -type f -name '*.json' -print -quit)" ]; then
    find "$new" -mindepth 1 ! -type f ! -type d -delete  # the files are read, nothing else: no links out of here
    rm -rf "$CACHE/$host.old"; [ -d "$CACHE/$host" ] && mv "$CACHE/$host" "$CACHE/$host.old"
    mv "$new" "$CACHE/$host"; rm -rf "$CACHE/$host.old"
    echo "$host: $(find "$CACHE/$host" -maxdepth 1 -type f -name '*.json' | wc -l) results"
  else
    failed=1
    echo "$host: could not fetch the results; $( [ -d "$CACHE/$host" ] && echo 'kept the last ones' || echo 'none yet' )" >&2
    sed 's/^/  /' "$work/tar-$host.log" >&2 || true
  fi
done <<< "$servers"

dirs=(); for host in $hosts; do [ -d "$CACHE/$host" ] && dirs+=("$CACHE/$host"); done
[ ${#dirs[@]} -gt 0 ] || { echo "no results from any test server" >&2; exit 1; }
"$PY" scripts/build_performance_page.py "${dirs[@]}" --out "$work/performance.json.new"

if [ "$MODE" = server ]; then
  install -m 644 "$work/performance.json.new" "$OUT.tmp" && mv "$OUT.tmp" "$OUT"
else
  cp "$work/performance.json.new" site/public/performance.json  # for npm run dev
  scp -q "$work/performance.json.new" "$SITE:sarfeh/www/performance.json.tmp"
  ssh "$SITE" 'chmod 644 ~/sarfeh/www/performance.json.tmp && mv ~/sarfeh/www/performance.json.tmp ~/sarfeh/www/performance.json'
fi
echo "updated: https://pendarsolutions.ir/sarfeh/performance/"
exit $failed
