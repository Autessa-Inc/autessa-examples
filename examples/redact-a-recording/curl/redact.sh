#!/usr/bin/env bash
# Redact card numbers from a recording with SecurePass, using only curl.
set -euo pipefail
API="${AUTESSA_BASE_URL:-https://api.autessa.com}"
FILE="${1:-$(dirname "$0")/../sample.wav}"

if [ -z "${AUTESSA_API_KEY:-}" ]; then
  echo "AUTESSA_API_KEY is not set. Get a key at https://builder.autessa.com/get-api-key, then:" >&2
  echo '  export AUTESSA_API_KEY="<keyId>:<secret>"' >&2
  exit 1
fi

curl -sS "$API/clients/call-redaction/redact" \
  -H "Authorization: $AUTESSA_API_KEY" \
  -F "file=@$FILE" \
  -F 'options={"types":["CARD_NUMBER"],"waitSeconds":120};type=application/json'
echo
