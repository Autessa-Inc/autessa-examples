#!/usr/bin/env bash
# The full loop against the local stub: diff (WIDENS, WILL PURCHASE), deploys that are refused (one
# message per refusal: widening access, which is checked first, then buying), the deploy with both
# allows, then diff again (no changes). Maven fails the build (exit 1) on a refusal; the TS and Python
# CLIs and the deploy action report the same refusals as exit 3 (widens access) and 4 (costs money).
# Prints only the Autessa lines of Maven's output.
#   python ../../_stub/mockrun.py --expect "POST /clients/deploy/apply" --expect-output "WILL PURCHASE" -- bash mock-run.sh
set -uo pipefail
cd "$(dirname "$0")"
autessa_lines() { grep -E 'Built|WILL PURCHASE|widen access|Stage dev|^\[INFO\]   [+~-] |Uploaded|Deployment|Refused:' | sed -E 's/^\[(INFO|ERROR)\] ?//' | awk '!seen[$0]++'; }

echo "== autessa-cdk:diff (dev)"
mvn --no-transfer-progress autessa-cdk:diff -Dautessa.stage=dev | autessa_lines

# Runs a deploy that must be refused with the message that names the given flag.
refused() {
  local flag=$1 cli=$2 why=$3; shift 3
  local out code
  out=$(mvn --no-transfer-progress autessa-cdk:deploy -Dautessa.stage=dev "$@" 2>&1); code=$?
  if [ "$code" -eq 0 ]; then echo "$out" | autessa_lines; echo "unexpected: deployed without $flag"; exit 1; fi
  if ! echo "$out" | grep -q "Refused:.*-D$flag=true"; then echo "$out" | tail -20; echo "unexpected: no refusal naming $flag"; exit 1; fi
  echo "$out" | grep -E 'Refused:' | sed -E 's/.*(Refused:)/\1/; s/ -> \[Help [0-9]+\]$//' | awk '!seen[$0]++' | head -1
  echo "maven exit $code (CLIs and the deploy action: exit $cli) : refused, $why"
}

echo "== autessa-cdk:deploy (dev) without allowWiden or allowPurchase"
refused autessa.allowWiden 3 "new grants widen access (checked before the purchase)"

echo "== autessa-cdk:deploy (dev) with allowWiden, without allowPurchase"
refused autessa.allowPurchase 4 "the member-line number costs money" -Dautessa.allowWiden=true

echo "== autessa-cdk:deploy (dev) with allowWiden and allowPurchase"
mvn --no-transfer-progress autessa-cdk:deploy -Dautessa.stage=dev -Dautessa.allowWiden=true -Dautessa.allowPurchase=true | grep -E 'Uploaded|Deployment' | sed -E 's/^\[INFO\] ?//'
[ "${PIPESTATUS[0]}" -eq 0 ] || exit 1

echo "== autessa-cdk:diff (dev, again)"
mvn --no-transfer-progress autessa-cdk:diff -Dautessa.stage=dev | grep -E 'Stage dev' | sed -E 's/^\[INFO\] ?//'
