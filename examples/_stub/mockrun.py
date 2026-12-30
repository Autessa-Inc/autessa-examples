# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Run any example command against the local stub, then check what it called.

    python examples/_stub/mockrun.py \
        --expect "POST /clients/aaf/inspect" --expect-output "BLOCK" \
        -- python agent.py

It starts the stub on a free port, sets the environment every example reads
(AUTESSA_MOCK=1, AUTESSA_BASE_URL, ANTHROPIC_BASE_URL, placeholder keys), runs the command,
prints the requests the stub saw, and exits non-zero when an expectation is not met.
No request leaves your machine: both base URLs point at the stub.

The CDKs refuse a placeholder tenant id (`your-tenant-id`, `<dev tenant id>`) before they send anything. So
while the command runs, the placeholders in an autessa.stages.yaml in the current folder are filled with stub
ids (`stub-dev`), and the file is put back as it was afterwards.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stub  # noqa: E402


# The CDKs' rule: empty, in brackets or with spaces, or with one of these words in it.
_PLACEHOLDER_WORDS = {"your", "example", "placeholder", "changeme", "todo", "tbd", "xxx", "tenant", "company"}
_TENANT = re.compile(r"^(\s*(?:-\s+)?tenant:\s*)(.*?)(\s+#.*)?$")
_NAME = re.compile(r"^\s*-\s+name:\s*['\"]?([A-Za-z0-9_-]+)")


def _is_placeholder(tenant: str) -> bool:
    t = tenant.strip().strip("'\"").strip()
    if not t or re.search(r"[<>{}\[\]\s]", t):
        return True
    return any(word in _PLACEHOLDER_WORDS for word in re.split(r"[^a-z0-9]+", t.lower()))


@contextlib.contextmanager
def _stub_tenants(folder: Path) -> Iterator[None]:
    """Fills placeholder tenants in folder/autessa.stages.yaml with stub ids while the command runs."""
    path = folder / "autessa.stages.yaml"
    original = path.read_bytes() if path.is_file() else None
    if original is None:
        yield
        return
    lines, stage, changed = original.decode("utf-8").splitlines(keepends=True), "stage", 0
    for i, line in enumerate(lines):
        body = line.rstrip("\r\n")
        name = _NAME.match(body)
        if name:
            stage = name.group(1)
        found = _TENANT.match(body)
        if found and _is_placeholder(found.group(2)):
            lines[i] = f"{found.group(1)}stub-{stage}{found.group(3) or ''}{line[len(body):]}"
            changed += 1
    if not changed:
        yield
        return
    path.write_bytes("".join(lines).encode("utf-8"))
    print(f"[mockrun] {path.name}: {changed} placeholder tenant(s) filled with stub ids for this run", flush=True)
    try:
        yield
    finally:
        path.write_bytes(original)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run an example in mock mode against the local stub.")
    parser.add_argument("--expect", action="append", default=[], help="A request the example must make, e.g. 'POST /clients/aaf/inspect'.")
    parser.add_argument("--expect-note", action="append", default=[], help="Text the stub's log must contain, e.g. 'TOOL_DEFINITIONS'.")
    parser.add_argument("--expect-output", action="append", default=[], help="Text the example must print.")
    parser.add_argument("--port", type=int, default=0, help="Stub port (default: a free one).")
    parser.add_argument("--env", action="append", default=[], help="Extra NAME=VALUE for the command.")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--expect-exit", type=int, default=0, help="The exit code the command should end with (default 0).")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):  # Windows consoles default to a legacy code page
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cmd = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not cmd:
        parser.error("give the command to run after --")

    stub.QUIET = os.environ.get("STUB_VERBOSE") != "1"  # print the stub's log after the output instead
    server = stub.serve("127.0.0.1", args.port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    env = dict(os.environ)
    # Examples name a Drive and a table in their prompts; these stand in for yours.
    env.setdefault("AUTESSA_DRIVE_ID", "drvStub1")
    env.setdefault("AUTESSA_TABLE_ID", "tblStub1")
    env.update({
        "AUTESSA_MOCK": "1",
        "AUTESSA_BASE_URL": base,
        "ANTHROPIC_BASE_URL": base,
        "AUTESSA_API_KEY": "stub-key:stub-secret",
        "AUTESSA_FIREWALL_ID": "fw_stub",
        "AUTESSA_DEPLOY_KEY": "stub-deploy:stub-secret",
        "AUTESSA_DEPLOY_KEY_DEV": "stub-deploy:dev",
        "AUTESSA_DEPLOY_KEY_PROD": "stub-deploy:prod",
        "ANTHROPIC_API_KEY": "stub-anthropic-key",
        "STUB_URL": base,
        "PYTHONUTF8": "1",
        "PYTHONUNBUFFERED": "1",
    })
    for pair in args.env:
        name, _, value = pair.partition("=")
        env[name] = value.replace("{STUB_URL}", base)
    print(f"[mockrun] stub on {base}; running: {' '.join(cmd)}", flush=True)
    shell = os.name == "nt"  # lets Windows find npm/npx/mvn .cmd shims
    with _stub_tenants(Path.cwd()):
        proc = subprocess.run(subprocess.list2cmdline(cmd) if shell else cmd, env=env, shell=shell, timeout=args.timeout,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    sys.stdout.write(proc.stdout)
    server.shutdown()

    seen = [f"{c['method']} {c['path']}" for c in stub.CALLS]
    notes = [f"{c['method']} {c['path']} {c['note']}" for c in stub.CALLS]
    print("\n[mockrun] What the stub saw, in order:", flush=True)
    for c in stub.CALLS:
        print(f"  {c['method']:4} {c['path']} -> {c['status']}  {c['note']}".rstrip())
    autessa = sorted({s for s in seen if " /clients/" in s})
    print("\n[mockrun] Autessa endpoints called:", flush=True)
    for s in autessa:
        print(f"  {s}  x{seen.count(s)}")
    if not autessa:
        print("  (none)")
    print(f"[mockrun] Anthropic (stub) calls: {sum(1 for s in seen if ' /v1/' in s or s.endswith(' /messages'))}")

    failures = []
    if proc.returncode != args.expect_exit:
        failures.append(f"the command exited with {proc.returncode} (expected {args.expect_exit})")
    failures += [f"no request matched '{e}'" for e in args.expect if not any(s.startswith(e) for s in seen)]
    failures += [f"no stub log line contained '{e}'" for e in args.expect_note if not any(e in n for n in notes)]
    failures += [f"the output did not contain '{e}'" for e in args.expect_output if e not in proc.stdout]
    if failures:
        print("[mockrun] FAIL: " + "; ".join(failures))
        return 1
    print("[mockrun] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
