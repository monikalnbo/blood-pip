#!/usr/bin/env python3
"""blood-pip: a minimal package manager for Blood ecosystem packages.

Blood itself has no central registry (packages are added from Git with
`blood pkg add github:owner/repo@tag`). blood-pip fills the pip-shaped
gap for local / vendored workflows:

  blood-pip list                 list packages in the index
  blood-pip search <text>        search name + description
  blood-pip install <name> [--target DIR]
                                 copy the package into DIR/vendor/<folder>
                                 and wire it into DIR/package.blood as a
                                 path dependency
  blood-pip info <name>          show index metadata

The index is a local JSON file (index.json next to this script, or
$BLOOD_PIP_INDEX). Package sources are local folders listed in the
index; when a package also has a GitHub repo, `blood pkg add
github:owner/repo@tag` remains the native way to fetch it.

This tool is written in Python on purpose: it is build tooling that
runs before/independently of the Blood toolchain, like pip itself is
not written in the language it installs packages for... (it is, but
the point stands: the manager must not depend on the packages it
manages). The libraries it installs are pure Blood.
"""

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

EXCLUDE_DIRS = {".blood", ".git", "vendor", "__pycache__", "target"}
EXCLUDE_SUFFIXES = {".ppm", ".png", ".obj"}


def load_index() -> tuple[dict, Path]:
    env = os.environ.get("BLOOD_PIP_INDEX")
    index_path = Path(env) if env else Path(__file__).with_name("index.json")
    if not index_path.exists():
        sys.exit(f"blood-pip: index not found: {index_path}")
    return json.loads(index_path.read_text(encoding="utf-8")), index_path


def packages(index: dict) -> list[dict]:
    return index.get("packages", [])


def find(index: dict, name: str) -> dict | None:
    for pkg in packages(index):
        if pkg["name"] == name or pkg.get("folder") == name:
            return pkg
    return None


def cmd_list(index: dict, _args) -> int:
    for pkg in packages(index):
        print(f"{pkg['name']} {pkg['version']} - {pkg['description']}")
    return 0


def cmd_search(index: dict, args) -> int:
    needle = args.text.lower()
    hits = [
        p for p in packages(index)
        if needle in p["name"].lower() or needle in p["description"].lower()
    ]
    for pkg in hits:
        print(f"{pkg['name']} {pkg['version']} - {pkg['description']}")
    if not hits:
        print(f"no packages match {args.text!r}")
    return 0


def cmd_info(index: dict, args) -> int:
    pkg = find(index, args.name)
    if pkg is None:
        print(f"blood-pip: unknown package {args.name!r}", file=sys.stderr)
        return 1
    for key in ("name", "version", "description", "folder", "repo", "license"):
        if key in pkg:
            print(f"{key}: {pkg[key]}")
    return 0


def wire_dependency(manifest: Path, pkg: dict, vendor_rel: str) -> str:
    """Insert a Dep entry into package.blood; returns what happened."""
    text = manifest.read_text(encoding="utf-8")
    dep = f'Dep {{ name: "{pkg["name"]}", source: .Path {{ path: "{vendor_rel}" }} }}'
    if f'name: "{pkg["name"]}"' in text and "Dep" in text:
        return "already wired"
    if "deps:" in text:
        text = text.replace("deps: [", f"deps: [\n        {dep}", 1)
    else:
        # Insert before the closing brace of the Package literal.
        idx = text.rstrip().rfind("}")
        text = text[:idx] + f"    deps: [\n        {dep}\n    ]\n" + text[idx:]
    manifest.write_text(text, encoding="utf-8")
    return "wired into package.blood"


def cmd_install(index: dict, args, index_path: Path) -> int:
    pkg = find(index, args.name)
    if pkg is None:
        print(f"blood-pip: unknown package {args.name!r} (try: blood-pip list)",
              file=sys.stderr)
        return 1
    source = (index_path.parent / pkg["path"]).resolve()
    if not (source / "package.blood").exists():
        print(f"blood-pip: source package missing package.blood: {source}",
              file=sys.stderr)
        return 1
    target = Path(args.target).resolve()
    manifest = target / "package.blood"
    if not manifest.exists():
        print(f"blood-pip: no package.blood in target {target} "
              "(create one with `blood new` first)", file=sys.stderr)
        return 1
    folder = pkg.get("folder", pkg["name"].replace("_", "-"))
    dest = target / "vendor" / folder
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    def ignore(_dir, names):
        return [n for n in names
                if n in EXCLUDE_DIRS or Path(n).suffix in EXCLUDE_SUFFIXES]

    shutil.copytree(source, dest, dirs_exist_ok=True, ignore=ignore)
    status = wire_dependency(manifest, pkg, f"vendor/{folder}")
    # Blood path dependencies must be workspace members, so the target
    # project root doubles as a workspace root: "." is the app itself,
    # "vendor/*" picks up every installed package.
    workspace = target / "workspace.blood"
    if not workspace.exists():
        workspace.write_text(
            'Workspace { members: [".", "vendor/*"] }\n', encoding="utf-8")
        status += ", created workspace.blood"
    print(f"installed {pkg['name']} {pkg['version']} -> {dest} ({status})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="blood-pip", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list packages in the index")
    p_search = sub.add_parser("search", help="search the index")
    p_search.add_argument("text")
    p_info = sub.add_parser("info", help="show package metadata")
    p_info.add_argument("name")
    p_install = sub.add_parser("install", help="install a package into a project")
    p_install.add_argument("name")
    p_install.add_argument("--target", default=".",
                           help="project directory with package.blood (default: .)")
    args = parser.parse_args(argv)
    index, index_path = load_index()
    if args.command == "list":
        return cmd_list(index, args)
    if args.command == "search":
        return cmd_search(index, args)
    if args.command == "info":
        return cmd_info(index, args)
    if args.command == "install":
        return cmd_install(index, args, index_path)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
