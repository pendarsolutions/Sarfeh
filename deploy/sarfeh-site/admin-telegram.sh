#!/usr/bin/env bash
# Turn on the owner's Telegram message for new price submissions (docs/provider-submissions.md). Run on the server,
# from your own terminal, so the bot's token never leaves it:
#
#   ssh -t ubuntu@159.195.110.103 bash sarfeh/src/deploy/sarfeh-site/admin-telegram.sh
#
# It asks for the bot's token (from @BotFather) and the chat id, sends a test message, and only when Telegram
# accepts it writes ~/sarfeh/state/admin-notify.json (readable by the owner alone). The service reads that file on
# every request, so nothing needs a restart.
set -euo pipefail
STATE="${SARFEH_STATE:-$HOME/sarfeh/state}"

read -rsp "Bot token (not shown as you paste): " TOKEN; echo
read -rp "Chat id: " CHAT
[ -n "$TOKEN" ] && [ -n "$CHAT" ] || { echo "Both are needed; nothing was changed."; exit 1; }

answer=$(curl -sS -m 20 "https://api.telegram.org/bot${TOKEN}/sendMessage" \
  --data-urlencode "chat_id=${CHAT}" \
  --data-urlencode "text=صرفه: از این پس درخواست‌های تازه ثبت قیمت اینجا خبر داده می‌شود.") || {
  echo "Telegram couldn't be reached; nothing was changed."; exit 1; }
case "$answer" in
  *'"ok":true'*) ;;
  *) echo "Telegram refused it: $(printf '%s' "$answer" | head -c 200)"; echo "Nothing was changed."; exit 1 ;;
esac

umask 077
python3 - "$TOKEN" "$CHAT" > "$STATE/admin-notify.json.tmp" <<'PY'
import json, sys
print(json.dumps({"telegram": {"token": sys.argv[1], "chat_id": sys.argv[2]}}))
PY
mv "$STATE/admin-notify.json.tmp" "$STATE/admin-notify.json"
echo "Done: a test message was sent, and new submissions will be announced there."
