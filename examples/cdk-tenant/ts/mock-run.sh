#!/usr/bin/env bash
# The full loop against the local stub: diff (WIDENS, WILL PURCHASE), deploys that are refused (exit 3:
# widens access, which wins when both apply; exit 4: costs money), the deploy with both allows, diff
# again (NOOP), then prod's diff.
#   python ../../_stub/mockrun.py --expect "POST /clients/deploy/apply" -- bash mock-run.sh
set -euo pipefail
cd "$(dirname "$0")"
# Runs a command that must be refused with the given exit code.
refused() { local want=$1 why=$2; shift 2; local code=0; "$@" || code=$?; if [ "$code" -ne "$want" ]; then echo "unexpected: exit $code (wanted $want)"; exit 1; fi; echo "exit $code : refused, $why"; }
echo "== diff --stage dev";    npx autessa-cdk diff --stage dev --no-color
echo "== deploy --stage dev (no allows)"
refused 3 "new grants widen access (checked before the purchase)" npx autessa-cdk deploy --stage dev --skip-build --no-color 2>&1 | grep -E '^Not deployed|^exit|^unexpected'
echo "== deploy --stage dev --allow-widen (no --allow-purchase)"
refused 4 "the ReturnsLine number costs money" npx autessa-cdk deploy --stage dev --skip-build --no-color --allow-widen 2>&1 | grep -E '^Not deployed|^exit|^unexpected'
echo "== deploy --stage dev --allow-widen --allow-purchase"
npx autessa-cdk deploy --stage dev --skip-build --no-color --allow-widen --allow-purchase   # new grants widen access; ReturnsLine buys a number
echo "== diff --stage dev (again)"; npx autessa-cdk diff --stage dev --skip-build --no-color
echo "== diff --stage prod --fail-on-widen"
refused 3 "prod would widen access" npx autessa-cdk diff --stage prod --skip-build --no-color --fail-on-widen
