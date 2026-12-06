#!/usr/bin/env bash
# Make a server a Sarfeh test server, and let the site server read its results (docs/performance-tests.md).
#
#   scripts/setup_bench_server.sh SSH_HOST LABEL [SITE]      from a laptop, at the repository root
#
# SSH_HOST is how this laptop reaches the server (a login with sudo; its host key must already be in this laptop's
# known_hosts). LABEL names the results, e.g. hostiran-2-4-50. SITE is the site server (default
# ubuntu@159.195.110.103). Safe to run again: it rewrites the same files.
#
# On the test server it installs scripts/sarfeh-bench.sh in /opt/sarfeh-bench, fio and sysbench, and
# /etc/cron.d/sarfeh-bench (every test every three hours, steal and latency every ten minutes, results in
# /var/lib/sarfeh-bench/results). It adds a user, sarfeh-results, whose only key is the site server's, and that key
# can do one thing: send the results folder as a tar stream. No shell, no forwarding, no other command. The test
# server is given no key to anything.
#
# On the site server it makes that key once (~/.ssh/sarfeh-bench-pull), adds SSH_HOST to ~/.ssh/config under the same
# name, and trusts the host key this laptop already trusts. Then add the server to
# deploy/sarfeh-site/performance-servers.json with fetch_from: SSH_HOST, and push.
set -euo pipefail
HOST="${1:?usage: setup_bench_server.sh SSH_HOST LABEL [SITE]}"; LABEL="${2:?usage: setup_bench_server.sh SSH_HOST LABEL [SITE]}"
SITE="${3:-ubuntu@159.195.110.103}"
case "$LABEL" in *[!a-z0-9-]*|"") echo "LABEL: lower-case letters, digits and dashes only" >&2; exit 1;; esac
case "$HOST" in *[!A-Za-z0-9._-]*) echo "SSH_HOST: a host name from ~/.ssh/config or an address" >&2; exit 1;; esac
cd "$(dirname "$0")/.."

ip=$(ssh -G "$HOST" | awk '$1 == "hostname" {print $2}'); port=$(ssh -G "$HOST" | awk '$1 == "port" {print $2}')
known=$(ssh-keygen -F "$([ "$port" = 22 ] && echo "$ip" || echo "[$ip]:$port")" | grep -v '^#' || true)
[ -n "$known" ] || { echo "this laptop has no host key for $ip; connect once with: ssh $HOST" >&2; exit 1; }

echo "== site server: the key that reads results"
pub=$(ssh "$SITE" 'k=~/.ssh/sarfeh-bench-pull; [ -f $k ] || ssh-keygen -q -t ed25519 -N "" -C sarfeh-bench-pull -f $k; cat $k.pub')

echo "== $HOST: the test, its schedule, and the results user"
ssh "$HOST" "sudo mkdir -p /opt/sarfeh-bench && sudo tee /opt/sarfeh-bench/sarfeh-bench.sh >/dev/null && sudo chmod 755 /opt/sarfeh-bench/sarfeh-bench.sh" < scripts/sarfeh-bench.sh
ssh "$HOST" "sudo LABEL='$LABEL' PUB='$pub' bash -s" <<'REMOTE'
set -euo pipefail
mkdir -p /var/lib/sarfeh-bench/results
chmod 755 /var/lib/sarfeh-bench /var/lib/sarfeh-bench/results
if ! command -v fio >/dev/null || ! command -v sysbench >/dev/null; then
  # --install adds what's missing; --quick checks every test works (its result is never counted)
  /opt/sarfeh-bench/sarfeh-bench.sh --install --quick --quiet --label setup-check --out /tmp/sarfeh-bench-check \
    --dir /var/lib/sarfeh-bench && rm -rf /tmp/sarfeh-bench-check
fi
cat > /etc/cron.d/sarfeh-bench <<EOF
# Sarfeh server test (docs/performance-tests.md): the light tests every 10 minutes, every test every 3 hours. Remove this file to stop.
*/10 * * * * root /opt/sarfeh-bench/sarfeh-bench.sh --quiet --label $LABEL --out /var/lib/sarfeh-bench/results --dir /var/lib/sarfeh-bench --only steal,latency >/dev/null 2>&1
5 */3 * * * root /opt/sarfeh-bench/sarfeh-bench.sh --quiet --label $LABEL --out /var/lib/sarfeh-bench/results --dir /var/lib/sarfeh-bench >/dev/null 2>&1
EOF
chmod 644 /etc/cron.d/sarfeh-bench
id sarfeh-results >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/sarfeh-results --shell /bin/sh sarfeh-results
passwd -l sarfeh-results >/dev/null
install -d -m 700 -o sarfeh-results -g sarfeh-results /var/lib/sarfeh-results/.ssh
printf 'restrict,command="tar -C /var/lib/sarfeh-bench/results -czf - ." %s\n' "$PUB" > /var/lib/sarfeh-results/.ssh/authorized_keys
chown sarfeh-results:sarfeh-results /var/lib/sarfeh-results/.ssh/authorized_keys
chmod 600 /var/lib/sarfeh-results/.ssh/authorized_keys
echo "cron: $(grep -c sarfeh-bench.sh /etc/cron.d/sarfeh-bench) lines; results so far: $(ls /var/lib/sarfeh-bench/results | wc -l)"
REMOTE

echo "== site server: reach $HOST as sarfeh-results"
ssh "$SITE" "HOST='$HOST' IP='$ip' PORT='$port' bash -s" <<REMOTE
set -euo pipefail
touch ~/.ssh/config ~/.ssh/known_hosts && chmod 600 ~/.ssh/config
python3 - "\$HOST" "\$IP" "\$PORT" <<'PY'
import pathlib, re, sys
host, ip, port = sys.argv[1:]
p = pathlib.Path.home() / ".ssh" / "config"
block = (f"# sarfeh-bench {host} (scripts/setup_bench_server.sh)\nHost {host}\n  HostName {ip}\n  Port {port}\n"
         f"  User sarfeh-results\n  IdentityFile ~/.ssh/sarfeh-bench-pull\n  IdentitiesOnly yes\n"
         f"  StrictHostKeyChecking yes\n# end sarfeh-bench {host}\n")
text = re.sub(rf"# sarfeh-bench {re.escape(host)} \(.*?# end sarfeh-bench {re.escape(host)}\n", "", p.read_text(), flags=re.S)
p.write_text(text.rstrip("\n") + ("\n\n" if text.strip() else "") + block)
PY
REMOTE
printf '%s\n' "$known" | ssh "$SITE" 'while IFS= read -r line; do grep -qxF "$line" ~/.ssh/known_hosts || echo "$line" >> ~/.ssh/known_hosts; done'

echo "== check: the site server reads the results"
ssh "$SITE" "ssh -o BatchMode=yes $HOST true | tar -tzf - | grep -c '\.json\$'" | sed 's/^/results the site server can read: /'
echo "done. Next: add $LABEL to deploy/sarfeh-site/performance-servers.json (fetch_from: $HOST) and push."
