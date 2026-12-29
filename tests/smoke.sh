#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
network=$(docker network create --internal "reminders-test-$$")
gateway=""
cleanup() {
  if [[ -n "$gateway" ]]; then docker stop -t 1 "$gateway" >/dev/null || true; fi
  docker network rm "$network" >/dev/null
}
trap cleanup EXIT
gateway=$(docker run -d --rm --network "$network" --network-alias gateway \
  --tmpfs /data:uid=1000,gid=1000 -e DATA_DIR=/data -e API_TOKEN=test-key \
  -e UI_AUTH_MODE=password -e UI_AUTH_PASSWORD=example-only \
  -v "$PWD/tests/test_gateway.mjs:/opt/whatsapp/test_gateway.mjs:ro" \
  --entrypoint node ghcr.io/faserf/whatsapp-gw:2.3.3 test_gateway.mjs)
docker run --rm --network "$network" --tmpfs /config \
  -v "$PWD/custom_components/whatsapp_reminders:/component:ro" \
  -v "$PWD/tests/smoke_reminders.py:/smoke.py:ro" \
  --entrypoint sh ghcr.io/home-assistant/home-assistant:stable -ec '
    mkdir -p /config/custom_components
    cp -r /component /config/custom_components/whatsapp_reminders
    PYTHONPATH=/config timeout 90 python /smoke.py'
