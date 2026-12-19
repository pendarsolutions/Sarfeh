#!/usr/bin/env bash
# The test container's whole job (Dockerfile): run sarfeh-bench.sh on the same schedule as a test server's cron
# (scripts/setup_bench_server.sh): the light tests every 10 minutes, every test every 3 hours at five past. Results
# and the disk test live on the app's persistent disk, /data, so a restart keeps them and the disk measured is the
# one a customer buys (the container's own filesystem is an overlay, which the test refuses).
#
# The site server reads the results over HTTPS: the app serves /results.tgz (every result so far, the same files a
# test server hands over by SSH) and /health. Nothing else is served, and the container holds no key to anything.
set -uo pipefail
LABEL="${SARFEH_LABEL:?set SARFEH_LABEL, e.g. paasta-proplus-2-4}"
DATA="${SARFEH_DATA:-/data}"
RESULTS="$DATA/results"; BENCH="$DATA/bench"; PUBLIC=/srv/public
mkdir -p "$RESULTS" "$BENCH" "$PUBLIC"
echo ok > "$PUBLIC/health"

publish() {
  tar -C "$RESULTS" -czf "$PUBLIC/results.tgz.tmp" . && mv "$PUBLIC/results.tgz.tmp" "$PUBLIC/results.tgz"
}
publish
python3 -m http.server "${PORT:-8080}" --bind 0.0.0.0 --directory "$PUBLIC" >/dev/null 2>&1 &
server=$!

run() {
  /opt/sarfeh-bench/sarfeh-bench.sh --quiet --label "$LABEL" --out "$RESULTS" --dir "$BENCH" "$@" \
    || echo "sarfeh-bench: a run failed ($*)" >&2
  publish
}

while kill -0 "$server" 2>/dev/null; do
  hour=$((10#$(date -u +%H))); minute=$((10#$(date -u +%M)))
  # cron's "5 */3 * * *": the full run in the ten minutes from five past every third hour
  if [ $((hour % 3)) -eq 0 ] && [ "$minute" -ge 5 ] && [ "$minute" -lt 15 ]; then
    run
  else
    run --only steal,latency,sites,dns
  fi
  # sleep to the next ten-minute mark (at least a minute), like */10
  now=$(date -u +%s); sleep $(( 600 - now % 600 < 60 ? 660 - now % 600 : 600 - now % 600 ))
done
echo "the results server stopped" >&2
exit 1
