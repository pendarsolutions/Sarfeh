#!/usr/bin/env bash
# Build the website for pendarsolutions.ir/sarfeh/ and put it on the server. prices.json is left alone (the server
# writes it: sarfeh-prices.timer), and so are performance.json (scripts/update_performance.sh puts it there) and
# experiences.json (the submit service writes it when the owner decides on a customer's experience).
# Run from the repository root:  deploy/sarfeh-site/deploy.sh [ssh-host]
set -euo pipefail
HOST="${1:-ubuntu@159.195.110.103}"
cd "$(dirname "$0")/../.."
(cd site && MSYS2_ENV_CONV_EXCL=SITE_BASE SITE_BASE=/sarfeh/ npm run build)
tar -C site/dist --exclude=./prices.json --exclude=./performance.json --exclude=./experiences.json -czf - . | ssh "$HOST" 'mkdir -p ~/sarfeh/www && tar -C ~/sarfeh/www -xzf -'
ssh "$HOST" 'bash -s' <<'REMOTE'
set -euo pipefail
cd ~/sarfeh/src && git pull -q --ff-only
# the price page was just put back as built: write the plain pages made from prices.json into it and beside it again
# (scripts/static_pages.py; the reader also writes them after every refresh)
python3 scripts/static_pages.py --www ~/sarfeh/www >/dev/null
cp deploy/sarfeh-site/compose.yml deploy/sarfeh-site/site.conf deploy/sarfeh-site/stats.py ~/sarfeh/
cd ~/sarfeh && mkdir -p logs stats stats-auth state
# the font of the visit pages: they are written outside the site's build, whose own copy changes its name every time
cp src/apps/web/src/pendar/fonts/Estedad-wght.woff2 stats/
# the secret nginx adds to the owner's requests to the submission service, made once (docs/provider-submissions.md);
# nginx's include of it must exist before the container starts, or Docker mounts an empty folder in its place
if [ ! -s state/admin-secret ]; then (umask 077; head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' > state/admin-secret); fi
(umask 077; printf 'proxy_set_header X-Sarfeh-Admin "%s";\n' "$(cat state/admin-secret)" > state/admin-nginx.conf)
docker compose up -d --build --quiet-pull
docker compose restart submit >/dev/null  # it runs the code in ./src, pulled above
docker exec sarfeh-site nginx -t -q && docker exec sarfeh-site nginx -s reload
# the live view's reader runs stats.py all the time: start it on the copy just put in place
if systemctl is-active -q sarfeh-stats-live; then sudo -n systemctl restart sarfeh-stats-live || echo "restart sarfeh-stats-live by hand"; fi
REMOTE
echo "deployed: https://pendarsolutions.ir/sarfeh/prices/"
