#!/usr/bin/env bash
# Put Sarfeh's server test on PaastaCloud as an app (docs/performance-tests.md, "On a container platform").
#
#   deploy/paas-bench/deploy.sh [--dry-run]       from the repository root, after `paasta login` on this machine
#
# Builds a context in a temporary folder (Dockerfile, run.sh, compose.yml and scripts/sarfeh-bench.sh) and deploys it
# as the app NAME on PLAN in REGION, billed BILLING, with the smallest disk of the region's cheapest class at /data
# (the CLI's default for a compose volume with --yes). Run it again to deploy a new sarfeh-bench.sh; /data stays.
set -euo pipefail
NAME="${NAME:-sarfeh-bench}"
PLAN="${PLAN:-proplus}"                                    # 2 cores, 4 GiB: the size of the Liara and Mahan servers
REGION="${REGION:-8c6dcf85-2d74-40c9-bbc2-8740f6548fbe}"   # Tehran, کلاستر ندا 1 (paasta.cloud/pricing)
BILLING="${BILLING:-monthly}"
cd "$(dirname "$0")/../.."
# the CLI's installer puts it in ~/.paasta/bin and adds that to PATH; a copy installed without PATH is found there too
command -v paasta >/dev/null || PATH="$HOME/.paasta/bin:${USERPROFILE:+$USERPROFILE/.paasta/bin:}$PATH"
command -v paasta >/dev/null || { echo "the paasta CLI isn't installed (paasta.cloud/docs/cli)" >&2; exit 1; }
paasta whoami >/dev/null || { echo "log in first: paasta login" >&2; exit 1; }
ctx=$(mktemp -d); trap 'rm -rf "$ctx"' EXIT
cp deploy/paas-bench/Dockerfile deploy/paas-bench/run.sh deploy/paas-bench/compose.yml scripts/sarfeh-bench.sh "$ctx/"
mv "$ctx/compose.yml" "$ctx/docker-compose.yml"
paasta deploy "$ctx" --name "$NAME" --plan "$PLAN" --region "$REGION" --billing "$BILLING" --yes "$@"
