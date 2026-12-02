#!/usr/bin/env bash
# Refresh pendarsolutions.ir/sarfeh/performance/: fetch every test server's results (deploy/sarfeh-site/
# performance-servers.json, fetch_from), summarize them into performance.json, and put it on the site server.
#   scripts/update_performance.sh [site-ssh-host]          from the repository root
set -euo pipefail
SITE="${1:-ubuntu@159.195.110.103}"
cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"; [ -x .venv/Scripts/python.exe ] && PY=.venv/Scripts/python.exe; [ -x .venv/bin/python ] && PY=.venv/bin/python
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
for host in $("$PY" -c 'import json; print(" ".join(s["fetch_from"] for s in json.load(open("deploy/sarfeh-site/performance-servers.json", encoding="utf-8"))["servers"]))'); do
  mkdir -p "$work/$host"
  ssh -o BatchMode=yes "$host" 'tar -C /var/lib/sarfeh-bench/results -cf - .' | tar -C "$work/$host" -xf -
done
"$PY" scripts/build_performance_page.py "$work"/* --out "$work/performance.json"
cp "$work/performance.json" site/public/performance.json  # for npm run dev
scp -q "$work/performance.json" "$SITE:sarfeh/www/performance.json"
echo "updated: https://pendarsolutions.ir/sarfeh/performance/"
