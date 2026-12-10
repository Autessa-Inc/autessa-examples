# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Switch every example from the preview builds to registry versions, in one step.

    python scripts/use-registry.py          # rewrite in place
    python scripts/use-registry.py --check  # only list what would change

Until the libraries are on the registries, the examples get the Autessa libraries from:

* Python: git URLs pinned to a commit, in deps/python/*.txt
* TypeScript: packed tarballs in deps/js/*.tgz, referenced as "file:../../deps/js/<name>-<version>.tgz"
* Java: the version property in deps/java/pom.xml (install autessa-java locally first)

This script reads deps/versions.json and rewrites those three places to plain registry versions.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="Print what would change; write nothing.")
    args = parser.parse_args()
    versions = json.loads((ROOT / "deps" / "versions.json").read_text(encoding="utf-8"))
    changed: list[str] = []

    def write(path: Path, old: str, new: str) -> None:
        if old != new:
            changed.append(path.relative_to(ROOT).as_posix())
            if not args.check:
                path.write_text(new, encoding="utf-8", newline="\n")

    # Python: "name @ git+https://...@sha#..." -> "name==version"
    for req in sorted((ROOT / "deps" / "python").glob("*.txt")):
        text = req.read_text(encoding="utf-8")
        new = re.sub(
            r"^([A-Za-z0-9_.-]+) @ git\+\S+$",
            lambda m: f"{m.group(1)}=={versions['python'][m.group(1)]}",
            text,
            flags=re.M,
        )
        write(req, text, new)

    # npm: "file:../../deps/js/<name>-<ver>.tgz" (any depth) -> "<version>"
    for pkg in sorted(ROOT.glob("examples/**/package.json")):
        if "node_modules" in pkg.parts:
            continue
        text = pkg.read_text(encoding="utf-8")
        data = json.loads(text)
        for section in ("dependencies", "devDependencies", "overrides"):
            for name, spec in list((data.get(section) or {}).items()):
                if isinstance(spec, str) and "deps/js/" in spec and name in versions["npm"]:
                    data[section][name] = versions["npm"][name]
        write(pkg, text, json.dumps(data, indent=2) + "\n")

    # Maven: <autessa.version>...</autessa.version> in deps/java/pom.xml
    pom = ROOT / "deps" / "java" / "pom.xml"
    if pom.exists():
        text = pom.read_text(encoding="utf-8")
        new = re.sub(r"<autessa.version>[^<]+</autessa.version>",
                     f"<autessa.version>{versions['maven']['autessa.version']}</autessa.version>", text)
        write(pom, text, new)

    verb = "Would change" if args.check else "Changed"
    print(f"{verb} {len(changed)} files" + (":\n  " + "\n  ".join(changed) if changed else "."))
    if not args.check and changed:
        print("Delete package-lock.json files in the TypeScript examples, then reinstall.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
