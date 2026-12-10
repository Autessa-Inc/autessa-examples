#!/usr/bin/env bash
# A tenant that already has Orders, and a table column the project dropped: the diff marks ADOPT and
# DELETES DATA, deploy is refused (exit 5, then 6), and goes through with --adopt and --allow-destructive.
#   STUB_EXISTING=Orders STUB_DROPPED_COLUMNS=ReturnPolicies.legacyCode python ../../_stub/mockrun.py \
#     --expect "POST /clients/deploy/apply" --expect-output "DELETES DATA" -- bash mock-adopt.sh
set -euo pipefail
cd "$(dirname "$0")"
# Runs a command that must be refused with the given exit code.
refused() { local want=$1 why=$2; shift 2; local code=0; "$@" || code=$?; if [ "$code" -ne "$want" ]; then echo "unexpected: exit $code (wanted $want)"; exit 1; fi; echo "exit $code : refused, $why"; }
allows="--allow-widen --allow-purchase"
echo "== diff --stage dev";    npx autessa-cdk diff --stage dev --no-color
echo "== deploy --stage dev (no --adopt)"
refused 5 "Orders is already in the tenant" npx autessa-cdk deploy --stage dev --skip-build --no-color $allows 2>&1 | grep -E '^Not deployed|^exit|^unexpected'
echo "== deploy --stage dev --adopt (no --allow-destructive)"
refused 6 "the deploy deletes ReturnPolicies.legacyCode" npx autessa-cdk deploy --stage dev --skip-build --no-color $allows --adopt 2>&1 | grep -E '^Not deployed|^exit|^unexpected'
echo "== deploy --stage dev --adopt --allow-destructive"
npx autessa-cdk deploy --stage dev --skip-build --no-color $allows --adopt --allow-destructive
echo "== diff --stage dev (again)"; npx autessa-cdk diff --stage dev --skip-build --no-color
