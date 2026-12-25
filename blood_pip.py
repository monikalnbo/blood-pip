#!/usr/bin/env python3
"""blood-pip: a minimal package manager for Blood ecosystem packages.

Blood itself has no central registry (packages are added from Git with
`blood pkg add github:owner/repo@tag`). blood-pip fills the pip-shaped
gap for local / vendored workflows:

  blood-pip list                      list packages in the index
  blood-pip search <text>             search name + description
  blood-pip info <name>               show index metadata
  blood-pip install <name> [--target DIR] [--sha256 HEX]
                                      copy the package into DIR/vendor/<folder>,
                                      wire it into DIR/package.blood, ensure
                                      DIR/workspace.blood exists, and record a
                                      SHA-256 digest in DIR/blood-pip.lock.json
  blood-pip uninstall <name> [--target DIR]
                                      remove DIR/vendor/<folder>, unwire it from
                                      DIR/package.blood, and update the lockfile
  blood-pip update [name] [--target DIR]
                                      refresh one or all locked packages from
                                      the index and update blood-pip.lock.json
  blood-pip verify [--target DIR]     verify installed vendor/ trees against
                                      SHA-256 digests in blood-pip.lock.json

The index is a local JSON file (index.json next to this script, or
$BLOOD_PIP_INDEX). Package sources are local folders listed in the
index; when a package also has a GitHub repo, `blood pkg add
github:owner/repo@tag` remains the native way to fetch it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

LOCKFILE_NAME = "blood-pip.lock.json"
LOCKFILE_VERSION = 1
EXCLUDE_DIRS = {".blood", ".git", "vendor", "__pycache__", "target"}


# ---------------------------------------------------------------------------
# Index & lockfile helpers
# ---------------------------------------------------------------------------

def load_index() -> tuple[dict, Path]:
    env = os.environ.get("BLOOD_PIP_INDEX")
    index_path = Path(env) if env else Path(__file__).with_name("index.json")
    if not index_path.exists():
        sys.exit(f"blood-pip: index not found: {index_path}")
    return json.loads(index_path.read_text(encoding="utf-8")), index_path


def packages(index: dict) -> list[dict]:
    return index.get("packages", [])


_BLOOD_VERSION_RE = re.compile(r"\bblood\s+(\d+\.\d+\.\d+)\b")


def detect_blood_version() -> str | None:
    """Detect the active `blood` compiler version from PATH, or None."""
    blood_bin = shutil.which("blood")
    if not blood_bin:
        return None
    try:
        res = subprocess.run(
            [blood_bin, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    m = _BLOOD_VERSION_RE.search(res.stdout + "\n" + res.stderr)
    return m.group(1) if m else None


def resolve_blood_version(
    pkg: dict,
    requested: str | None = None,
) -> tuple[str, str, str]:
    """Resolve (source_rel_path, blood_version, tag) for a package.

    When `requested` is explicitly given and unsupported, raises ValueError.
    When auto-detected and unsupported, warns to stderr and falls back to the
    package's default `path`.
    """
    versions: dict = pkg.get("blood_versions") or {}
    if not versions:
        return pkg["path"], requested or "", ""

    supported = sorted(versions.keys())
    if requested is not None:
        entry = versions.get(requested)
        if entry is None:
            raise ValueError(
                f"blood-pip: {pkg['name']} has no adaptation for Blood {requested} "
                f"(supported: {', '.join(supported)})"
            )
        return entry.get("path", pkg["path"]), requested, entry.get("tag", "")

    detected = detect_blood_version()
    if detected is not None:
        entry = versions.get(detected)
        if entry is not None:
            return entry.get("path", pkg["path"]), detected, entry.get("tag", "")
        print(
            f"blood-pip: warning: {pkg['name']} has no pinned adaptation for "
            f"detected Blood {detected} (supported: {', '.join(supported)}); "
            f"falling back to default path",
            file=sys.stderr,
        )
        return pkg["path"], detected, ""

    return pkg["path"], "", ""


def find(index: dict, name: str) -> dict | None:
    for pkg in packages(index):
        if pkg["name"] == name or pkg.get("folder") == name:
            return pkg
    return None


def compute_tree_sha256(directory: Path) -> tuple[str, int]:
    """Return a deterministic (sha256_hex, file_count) for a package tree."""
    digest = hashlib.sha256()
    files: list[Path] = []
    for root, dirnames, filenames in os.walk(directory):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS)
        for fname in sorted(filenames):
            files.append(Path(root) / fname)

    files.sort(key=lambda p: p.relative_to(directory).as_posix())
    for fpath in files:
        rel = fpath.relative_to(directory).as_posix().encode("utf-8")
        data = fpath.read_bytes()
        digest.update(rel)
        digest.update(b"\0")
        digest.update(str(len(data)).encode("ascii"))
        digest.update(b"\0")
        digest.update(data)
        digest.update(b"\0")
    return digest.hexdigest(), len(files)


def load_lockfile(target: Path) -> dict:
    lock_path = target / LOCKFILE_NAME
    if not lock_path.exists():
        return {"lockfile_version": LOCKFILE_VERSION, "packages": {}}
    return json.loads(lock_path.read_text(encoding="utf-8"))


def save_lockfile(target: Path, lock: dict) -> None:
    lock_path = target / LOCKFILE_NAME
    lock["lockfile_version"] = LOCKFILE_VERSION
    sorted_pkgs = {k: lock["packages"][k] for k in sorted(lock["packages"])}
    lock["packages"] = sorted_pkgs
    lock_path.write_text(
        json.dumps(lock, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Comment/string-aware scanner for Blood package.blood manifests
# ---------------------------------------------------------------------------

def _skip_string(text: str, i: int) -> int:
    """Given text[i] == '\"', return index just past the closing quote."""
    n = len(text)
    i += 1
    while i < n:
        ch = text[i]
        if ch == "\\":
            i += 2
        elif ch == '"':
            return i + 1
        else:
            i += 1
    raise ValueError("unterminated string literal in package.blood")


def _skip_comment(text: str, i: int) -> int | None:
    """If a line/block comment starts at i, return index past it; else None."""
    if text.startswith("//", i):
        nl = text.find("\n", i + 2)
        return len(text) if nl == -1 else nl + 1
    if text.startswith("/*", i):
        depth = 1
        j = i + 2
        n = len(text)
        while j < n and depth > 0:
            if text.startswith("/*", j):
                depth += 1
                j += 2
            elif text.startswith("*/", j):
                depth -= 1
                j += 2
            else:
                j += 1
        if depth != 0:
            raise ValueError("unterminated block comment in package.blood")
        return j
    return None


def _find_matching_delim(text: str, open_idx: int, open_ch: str, close_ch: str) -> int:
    """Find matching closing delimiter, ignoring strings and comments."""
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        end_c = _skip_comment(text, i)
        if end_c is not None:
            i = end_c
            continue
        ch = text[i]
        if ch == '"':
            i = _skip_string(text, i)
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError(f"unterminated '{open_ch}' in package.blood")


def _find_package_block(text: str) -> tuple[int, int]:
    """Return (open_brace_idx, close_brace_idx) for the top-level Package { ... }."""
    i = 0
    n = len(text)
    while i < n:
        end_c = _skip_comment(text, i)
        if end_c is not None:
            i = end_c
            continue
        ch = text[i]
        if ch == '"':
            i = _skip_string(text, i)
            continue
        if ch == "P" and text[i:i + 7] == "Package":
            prev_ok = i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")
            after = i + 7
            next_ok = after >= n or not (text[after].isalnum() or text[after] == "_")
            if prev_ok and next_ok:
                j = after
                while j < n:
                    end_c2 = _skip_comment(text, j)
                    if end_c2 is not None:
                        j = end_c2
                        continue
                    if text[j].isspace():
                        j += 1
                        continue
                    break
                if j < n and text[j] == "{":
                    close_idx = _find_matching_delim(text, j, "{", "}")
                    return j, close_idx
        i += 1
    raise ValueError("could not find top-level Package { ... } in package.blood")


def _find_deps_array(text: str, pkg_open: int, pkg_close: int) -> tuple[int, int, int] | None:
    """Return (label_start, open_bracket, close_bracket) for top-level deps: [...]."""
    depth = 0
    i = pkg_open + 1
    while i < pkg_close:
        end_c = _skip_comment(text, i)
        if end_c is not None:
            i = end_c
            continue
        ch = text[i]
        if ch == '"':
            i = _skip_string(text, i)
            continue
        if ch in "{[":
            depth += 1
            i += 1
            continue
        if ch in "}]":
            depth -= 1
            i += 1
            continue
        if depth == 0 and ch == "d" and text[i:i + 4] == "deps":
            prev_ok = i == pkg_open + 1 or not (text[i - 1].isalnum() or text[i - 1] == "_")
            after = i + 4
            next_ok = after >= pkg_close or not (text[after].isalnum() or text[after] == "_")
            if prev_ok and next_ok:
                j = after
                while j < pkg_close and text[j].isspace():
                    j += 1
                if j < pkg_close and text[j] == ":":
                    j += 1
                    while j < pkg_close:
                        end_c2 = _skip_comment(text, j)
                        if end_c2 is not None:
                            j = end_c2
                            continue
                        if text[j].isspace():
                            j += 1
                            continue
                        break
                    if j < pkg_close and text[j] == "[":
                        close_b = _find_matching_delim(text, j, "[", "]")
                        return i, j, close_b
        i += 1
    return None


def _split_array_items(text: str, open_b: int, close_b: int) -> list[tuple[int, int, str]]:
    """Split top-level items inside [...] into (start, end, stripped_text)."""
    items: list[tuple[int, int, str]] = []
    i = open_b + 1
    depth = 0
    item_start: int | None = None

    while i < close_b:
        end_c = _skip_comment(text, i)
        if end_c is not None:
            i = end_c
            continue
        ch = text[i]
        if ch == '"':
            if item_start is None:
                item_start = i
            i = _skip_string(text, i)
            continue
        if depth == 0 and ch == ",":
            if item_start is not None:
                end = i
                while end > item_start and text[end - 1].isspace():
                    end -= 1
                items.append((item_start, end, text[item_start:end]))
                item_start = None
            i += 1
            continue
        if ch in "{[":
            if item_start is None:
                item_start = i
            depth += 1
            i += 1
            continue
        if ch in "}]":
            depth -= 1
            i += 1
            continue
        if not ch.isspace() and item_start is None:
            item_start = i
        i += 1

    if item_start is not None:
        end = close_b
        while end > item_start and text[end - 1].isspace():
            end -= 1
        if end > item_start:
            items.append((item_start, end, text[item_start:end]))
    return items


_DEP_NAME_RE = re.compile(r'\bname\s*:\s*"((?:\\.|[^"\\])*)"')


def _dep_item_name(item_text: str) -> str | None:
    """Extract the top-level `name: "..."` value from a Dep { ... } item."""
    stripped = item_text.lstrip()
    if not stripped.startswith("Dep"):
        return None
    brace = stripped.find("{")
    if brace == -1:
        return None
    try:
        close_b = _find_matching_delim(stripped, brace, "{", "}")
    except ValueError:
        return None

    depth = 0
    i = brace + 1
    while i < close_b:
        end_c = _skip_comment(stripped, i)
        if end_c is not None:
            i = end_c
            continue
        ch = stripped[i]
        if ch == '"':
            i = _skip_string(stripped, i)
            continue
        if ch in "{[":
            depth += 1
            i += 1
            continue
        if ch in "}]":
            depth -= 1
            i += 1
            continue
        if depth == 0 and ch == "n":
            m = _DEP_NAME_RE.match(stripped, i)
            if m:
                return bytes(m.group(1), "utf-8").decode("unicode_escape")
        i += 1
    return None


def _format_deps_block(dep_texts: list[str]) -> str:
    if not dep_texts:
        return "[]"
    inner = ",\n".join(f"        {d}" for d in dep_texts)
    return f"[\n{inner},\n    ]"


def wire_dependency(manifest: Path, pkg: dict, vendor_rel: str) -> str:
    """Insert a Dep entry into package.blood safely (comma- & comment-aware)."""
    text = manifest.read_text(encoding="utf-8")
    pkg_open, pkg_close = _find_package_block(text)
    new_dep = f'Dep {{ name: "{pkg["name"]}", source: .Path {{ path: "{vendor_rel}" }} }}'

    deps_info = _find_deps_array(text, pkg_open, pkg_close)
    if deps_info is not None:
        _, open_b, close_b = deps_info
        existing = _split_array_items(text, open_b, close_b)
        for _, _, item_text in existing:
            if _dep_item_name(item_text) == pkg["name"]:
                return "already wired"
        dep_texts = [item_text for _, _, item_text in existing] + [new_dep]
        updated = text[:open_b] + _format_deps_block(dep_texts) + text[close_b + 1:]
        manifest.write_text(updated, encoding="utf-8")
        return "wired into package.blood"

    # No deps: field yet; insert cleanly right before Package's closing brace.
    prefix = text[:pkg_close].rstrip(" \t\r\n")
    sep = "\n" if prefix and not prefix.endswith("{") else "\n"
    updated = (
        prefix
        + sep
        + f"    deps: {_format_deps_block([new_dep])}\n"
        + text[pkg_close:]
    )
    manifest.write_text(updated, encoding="utf-8")
    return "wired into package.blood"


def unwire_dependency(manifest: Path, pkg_name: str) -> str:
    """Remove matching Dep entries for pkg_name from package.blood."""
    text = manifest.read_text(encoding="utf-8")
    pkg_open, pkg_close = _find_package_block(text)
    deps_info = _find_deps_array(text, pkg_open, pkg_close)
    if deps_info is None:
        return "not in package.blood"
    _, open_b, close_b = deps_info
    existing = _split_array_items(text, open_b, close_b)
    kept = [item_text for _, _, item_text in existing if _dep_item_name(item_text) != pkg_name]
    if len(kept) == len(existing):
        return "not in package.blood"
    updated = text[:open_b] + _format_deps_block(kept) + text[close_b + 1:]
    manifest.write_text(updated, encoding="utf-8")
    return "removed from package.blood"


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def _copy_package(source: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    def ignore(_dir: str, names: list[str]) -> list[str]:
        return [n for n in names if n in EXCLUDE_DIRS]

    shutil.copytree(source, dest, dirs_exist_ok=True, ignore=ignore)


def _install_one(
    pkg: dict,
    index_path: Path,
    target: Path,
    expected_sha256: str | None = None,
    blood_version: str | None = None,
) -> tuple[str, str, int, str, str]:
    """Copy, wire, ensure workspace.blood, and update lockfile.

    Returns (status_message, new_sha256, file_count, resolved_blood_version, tag).
    """
    rel_path, resolved_bv, tag = resolve_blood_version(pkg, blood_version)
    source = (index_path.parent / rel_path).resolve()
    if not (source / "package.blood").exists():
        raise FileNotFoundError(
            f"blood-pip: source package missing package.blood: {source}"
        )
    manifest = target / "package.blood"
    if not manifest.exists():
        raise FileNotFoundError(
            f"blood-pip: no package.blood in target {target} "
            "(create one with `blood new` first)"
        )

    sha, file_count = compute_tree_sha256(source)
    if expected_sha256 is not None and sha.lower() != expected_sha256.lower():
        raise ValueError(
            f"blood-pip: SHA-256 mismatch for {pkg['name']}: "
            f"expected {expected_sha256.lower()}, got {sha}"
        )

    folder = pkg.get("folder", pkg["name"].replace("_", "-"))
    dest = target / "vendor" / folder
    _copy_package(source, dest)

    # Re-hash installed tree to catch copy issues.
    installed_sha, installed_count = compute_tree_sha256(dest)
    if installed_sha != sha:
        raise RuntimeError(
            f"blood-pip: installed tree integrity mismatch for {pkg['name']}"
        )

    status = wire_dependency(manifest, pkg, f"vendor/{folder}")
    workspace = target / "workspace.blood"
    if not workspace.exists():
        workspace.write_text(
            'Workspace { members: [".", "vendor/*"] }\n', encoding="utf-8"
        )
        status += ", created workspace.blood"

    lock = load_lockfile(target)
    lock["packages"][pkg["name"]] = {
        "name": pkg["name"],
        "version": pkg["version"],
        "blood_version": resolved_bv,
        "tag": tag,
        "folder": folder,
        "path": f"vendor/{folder}",
        "sha256": installed_sha,
        "file_count": installed_count,
        "repo": pkg.get("repo", ""),
    }
    save_lockfile(target, lock)
    return status, installed_sha, installed_count, resolved_bv, tag


def cmd_list(index: dict, _args: argparse.Namespace) -> int:
    for pkg in packages(index):
        print(f"{pkg['name']} {pkg['version']} - {pkg['description']}")
    return 0


def cmd_search(index: dict, args: argparse.Namespace) -> int:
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


def cmd_info(index: dict, args: argparse.Namespace) -> int:
    pkg = find(index, args.name)
    if pkg is None:
        print(f"blood-pip: unknown package {args.name!r}", file=sys.stderr)
        return 1
    for key in ("name", "version", "description", "folder", "repo", "license"):
        if key in pkg:
            print(f"{key}: {pkg[key]}")
    versions = pkg.get("blood_versions") or {}
    if versions:
        summary = ", ".join(
            f"{bv} ({info.get('tag', info.get('path', ''))})"
            for bv, info in sorted(versions.items())
        )
        print(f"blood_versions: {summary}")
    return 0


def cmd_install(index: dict, args: argparse.Namespace, index_path: Path) -> int:
    pkg = find(index, args.name)
    if pkg is None:
        print(
            f"blood-pip: unknown package {args.name!r} (try: blood-pip list)",
            file=sys.stderr,
        )
        return 1
    target = Path(args.target).resolve()
    try:
        status, sha, file_count, bv, tag = _install_one(
            pkg,
            index_path,
            target,
            expected_sha256=args.sha256,
            blood_version=args.blood_version,
        )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    folder = pkg.get("folder", pkg["name"].replace("_", "-"))
    dest = target / "vendor" / folder
    bv_info = f", blood={bv}" + (f" [{tag}]" if tag else "") if bv else ""
    print(
        f"installed {pkg['name']} {pkg['version']} -> {dest} "
        f"({status}; {file_count} files{bv_info}, sha256={sha[:12]}...)"
    )
    return 0


def cmd_uninstall(index: dict, args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    manifest = target / "package.blood"
    if not manifest.exists():
        print(f"blood-pip: no package.blood in target {target}", file=sys.stderr)
        return 1

    lock = load_lockfile(target)
    locked = lock["packages"].get(args.name)
    pkg = find(index, args.name)

    if locked is not None:
        pkg_name = locked["name"]
        folder = locked["folder"]
    elif pkg is not None:
        pkg_name = pkg["name"]
        folder = pkg.get("folder", pkg_name.replace("_", "-"))
    else:
        # Fallback: allow uninstalling by folder name recorded in lockfile.
        match = next(
            (v for v in lock["packages"].values() if v.get("folder") == args.name),
            None,
        )
        if match is None:
            print(f"blood-pip: package {args.name!r} is not installed", file=sys.stderr)
            return 1
        pkg_name = match["name"]
        folder = match["folder"]

    dest = target / "vendor" / folder
    removed_dir = False
    if dest.exists():
        shutil.rmtree(dest)
        removed_dir = True

    wire_status = unwire_dependency(manifest, pkg_name)
    removed_lock = lock["packages"].pop(pkg_name, None) is not None
    if removed_lock:
        save_lockfile(target, lock)

    if not removed_dir and wire_status == "not in package.blood" and not removed_lock:
        print(f"blood-pip: package {pkg_name!r} is not installed", file=sys.stderr)
        return 1

    parts = [wire_status]
    if removed_dir:
        parts.insert(0, f"deleted {dest}")
    if removed_lock:
        parts.append("updated lockfile")
    print(f"uninstalled {pkg_name} ({', '.join(parts)})")
    return 0


def cmd_update(index: dict, args: argparse.Namespace, index_path: Path) -> int:
    target = Path(args.target).resolve()
    lock = load_lockfile(target)

    if args.name:
        pkg = find(index, args.name)
        if pkg is None:
            print(f"blood-pip: unknown package {args.name!r}", file=sys.stderr)
            return 1
        names = [pkg["name"]]
    else:
        names = list(lock["packages"].keys())
        if not names:
            print("blood-pip: no packages recorded in lockfile")
            return 0

    rc = 0
    for name in names:
        pkg = find(index, name)
        if pkg is None:
            print(f"blood-pip: locked package {name!r} not found in index", file=sys.stderr)
            rc = 1
            continue
        old = lock["packages"].get(name, {})
        old_sha = old.get("sha256")
        use_bv = args.blood_version if args.blood_version is not None else (old.get("blood_version") or None)
        try:
            _, new_sha, file_count, bv, tag = _install_one(
                pkg, index_path, target, blood_version=use_bv
            )
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            print(str(exc), file=sys.stderr)
            rc = 1
            continue
        bv_info = f", blood={bv}" if bv else ""
        if old_sha == new_sha:
            print(f"up-to-date {pkg['name']} {pkg['version']} ({file_count} files{bv_info}, sha256={new_sha[:12]}...)")
        else:
            print(
                f"updated {pkg['name']} {pkg['version']} "
                f"({file_count} files{bv_info}, sha256={new_sha[:12]}...)"
            )
    return rc


def cmd_verify(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    lock = load_lockfile(target)
    if not lock["packages"]:
        print("blood-pip: no packages recorded in lockfile")
        return 0

    ok = True
    for name, entry in lock["packages"].items():
        dest = target / entry["path"]
        if not dest.exists():
            print(f"MISSING {name}: {dest}", file=sys.stderr)
            ok = False
            continue
        actual_sha, actual_count = compute_tree_sha256(dest)
        if actual_sha != entry["sha256"]:
            print(
                f"MODIFIED {name}: expected {entry['sha256'][:12]}..., "
                f"got {actual_sha[:12]}...",
                file=sys.stderr,
            )
            ok = False
        else:
            print(f"OK {name} {entry['version']} ({actual_count} files, sha256={actual_sha[:12]}...)")
    return 0 if ok else 1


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
    p_install.add_argument("--target", default=".", help="project directory with package.blood")
    p_install.add_argument("--sha256", default=None, help="expected tree SHA-256 hex digest")
    p_install.add_argument("--blood-version", default=None, help="target Blood compiler version (e.g. 0.0.22)")

    p_uninstall = sub.add_parser("uninstall", help="uninstall a package from a project")
    p_uninstall.add_argument("name")
    p_uninstall.add_argument("--target", default=".", help="project directory with package.blood")

    p_update = sub.add_parser("update", help="update one or all locked packages")
    p_update.add_argument("name", nargs="?", default=None, help="package name (omit for all)")
    p_update.add_argument("--target", default=".", help="project directory with package.blood")
    p_update.add_argument("--blood-version", default=None, help="target Blood compiler version (e.g. 0.0.22)")

    p_verify = sub.add_parser("verify", help="verify installed packages against lockfile")
    p_verify.add_argument("--target", default=".", help="project directory with package.blood")

    args = parser.parse_args(argv)
    if args.command == "verify":
        return cmd_verify(args)

    index, index_path = load_index()
    if args.command == "list":
        return cmd_list(index, args)
    if args.command == "search":
        return cmd_search(index, args)
    if args.command == "info":
        return cmd_info(index, args)
    if args.command == "install":
        return cmd_install(index, args, index_path)
    if args.command == "uninstall":
        return cmd_uninstall(index, args)
    if args.command == "update":
        return cmd_update(index, args, index_path)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
