#!/bin/bash
# Saves your Claude key in a private file on this Mac, then tests it.
cd "$(dirname "$0")" || exit 1
echo "Paste your Claude key and press Enter."
echo "Nothing will appear as you paste. That's on purpose, so nobody can read it."
read -r -s KEY
KEY="$(printf '%s' "$KEY" | tr -d '[:space:]')"
case "$KEY" in
  sk-ant-*) ;;
  *) echo "That doesn't look like a Claude key. They start with sk-ant-. Nothing was saved."; exit 1 ;;
esac
LIMIT="$(sed -n 's/^HECKLER_DAILY_LIMIT_USD=//p' .env 2>/dev/null | tail -1)"
umask 077
printf '# Private. Never share this file.\nANTHROPIC_API_KEY=%s\n# The most Brian may spend on Claude in one day, in US dollars.\nHECKLER_DAILY_LIMIT_USD=%s\n' \
  "$KEY" "${LIMIT:-0.05}" > .env.new && mv .env.new .env && chmod 600 .env || { echo "I couldn't save it."; exit 1; }
unset KEY
echo "Saved."
bash start.sh --test-key
