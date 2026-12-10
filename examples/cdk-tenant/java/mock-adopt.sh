#!/usr/bin/env bash
# A tenant that already has the members table, and a table column the project dropped: the diff marks
# ADOPT and DELETES DATA, deploy is refused (the CLIs and the deploy action: exit 5, then 6), and goes
# through with both flags.
#   STUB_EXISTING=members STUB_DROPPED_COLUMNS=cases.legacyCode python ../../_stub/mockrun.py \
#     --expect "POST /clients/deploy/apply" --expect-output "DELETES DATA" -- bash mock-adopt.sh
set -uo pipefail
cd "$(dirname "$0")"
allows="-Dautessa.allowWiden=true -Dautessa.allowPurchase=true"
autessa_lines() { grep -E 'ADOPT|DELETES DATA|Stage dev|Deployment|Refused:' | sed -E 's/^\[(INFO|ERROR)\] ?//; s/ -> \[Help [0-9]+\]$//' | awk '!seen[$0]++'; }

# Runs a deploy that must be refused with the message that names the given flag.
refused() {
  local flag=$1; shift
  local out code
  out=$(mvn --no-transfer-progress autessa-cdk:deploy -Dautessa.stage=dev $allows "$@" 2>&1); code=$?
  if [ "$code" -eq 0 ]; then echo "unexpected: deployed without $flag"; exit 1; fi
  if ! echo "$out" | grep -q "Refused:.*-D$flag=true"; then echo "$out" | tail -20; echo "unexpected: no refusal naming $flag"; exit 1; fi
  echo "$out" | grep -E 'Refused:' | sed -E 's/.*(Refused:)/\1/; s/ -> \[Help [0-9]+\]$//' | awk '!seen[$0]++' | head -1
}

echo "== autessa-cdk:diff (dev)"
mvn --no-transfer-progress autessa-cdk:diff -Dautessa.stage=dev | autessa_lines
echo "== autessa-cdk:deploy (dev) without adopt"
refused autessa.adopt
echo "== autessa-cdk:deploy (dev) with adopt, without allowDestructive"
refused autessa.allowDestructive -Dautessa.adopt=true
echo "== autessa-cdk:deploy (dev) with adopt and allowDestructive"
mvn --no-transfer-progress autessa-cdk:deploy -Dautessa.stage=dev $allows -Dautessa.adopt=true -Dautessa.allowDestructive=true | autessa_lines
[ "${PIPESTATUS[0]}" -eq 0 ] || exit 1
echo "== autessa-cdk:diff (dev, again)"
mvn --no-transfer-progress autessa-cdk:diff -Dautessa.stage=dev | grep -E 'Stage dev' | sed -E 's/^\[INFO\] ?//'
