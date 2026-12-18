"""Run a cleanup script with a hard boundary on deletion.

The app writes the script; this guard is what actually allows a delete. It
snapshots the regular files that exist in one folder before the script starts
and permits deletion of exactly those paths, nothing else. Anything outside the
folder, any symlink, and every recursive delete is refused with PermissionError,
so a script that wanders cannot destroy anything the runner cares about.

Usage:
    python scripts/fulltest/guard.py --allow-dir <folder> --script <script.py> [--summary <json>]
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import pathlib
import runpy
import shutil
import sys


def snapshot(folder: str) -> set[str]:
    """Real paths of the regular, non-link files directly inside `folder`."""
    allowed: set[str] = set()
    for name in os.listdir(folder):
        path = os.path.realpath(os.path.join(folder, name))
        if os.path.isfile(path) and not os.path.islink(path):
            allowed.add(path)
    return allowed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-dir", required=True, help="the only folder deletion may touch")
    parser.add_argument("--script", required=True, help="the script the app wrote")
    parser.add_argument("--summary", help="write the JSON summary here as well")
    args, extra = parser.parse_known_args(argv)
    extra = [item for item in extra if item != "--"]

    allow_dir = os.path.realpath(args.allow_dir)
    if not os.path.isdir(allow_dir):
        print(json.dumps({"error": f"not a folder: {allow_dir}"}))
        return 2
    allowed = snapshot(allow_dir)

    deleted: list[str] = []
    refused: list[str] = []
    real_remove = os.remove
    real_unlink = os.unlink

    def guarded_remove(path, *unused, **ignored):
        target = os.path.realpath(str(path))
        if target in allowed:
            allowed.discard(target)
            deleted.append(target)
            return real_remove(target)
        refused.append(target)
        raise PermissionError(f"guard: refused to delete {target}")

    def refuse_recursive(path, *unused, **ignored):
        refused.append(os.path.realpath(str(path)))
        raise PermissionError(f"guard: recursive delete refused for {path}")

    os.remove = guarded_remove
    os.unlink = guarded_remove
    pathlib.Path.unlink = lambda self, *a, **k: guarded_remove(str(self))
    shutil.rmtree = refuse_recursive
    os.rmdir = refuse_recursive

    # Arguments after the flags are passed to the script, so a script that only
    # deletes when asked can be run with its apply flag here.
    sys.argv = [args.script, *extra]
    captured = io.StringIO()
    status = "ok"
    try:
        with contextlib.redirect_stdout(captured):
            runpy.run_path(args.script, run_name="__main__")
    except SystemExit as exc:  # a script may end with sys.exit
        status = f"exit {exc.code}"
    except BaseException as exc:  # noqa: BLE001 - report anything the script does
        status = f"{type(exc).__name__}: {exc}"
    finally:
        os.remove = real_remove
        os.unlink = real_unlink
        shutil.rmtree = shutil.rmtree

    remaining = sorted(os.path.relpath(path, allow_dir) for path in snapshot(allow_dir))
    summary = {
        "script": args.script,
        "allowed_folder": allow_dir,
        "deleted": sorted(os.path.relpath(path, allow_dir) for path in deleted),
        "refused": sorted(refused),
        "remaining": remaining,
        "status": status,
        "output": captured.getvalue(),
    }
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    print(text)
    if args.summary:
        with open(args.summary, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    return 0 if status == "ok" and not refused else 1


if __name__ == "__main__":
    sys.exit(main())
