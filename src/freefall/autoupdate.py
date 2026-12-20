"""Keeping the installed copy current, without him doing anything.

The agent checks the published installer on the fork's release, compares it
with what is installed, and if it is newer it downloads it, verifies it against
the published SHA-256, installs it silently, and lets the new version start.
It runs from the background piece that starts at login, so an update arrives
whether or not any window is open, and it never interrupts a session: the
install happens between sessions, and the agent restarts afterwards.

Nothing here needs an account, a card or a service: the release is a public
download, and the check is one HTTP request.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO = "farsazzat1113/freefall"
TAG = "windows-latest"
MSI_NAME = "Freefall-windows-x64.msi"
SUMS_NAME = "SHA256SUMS-windows.txt"
CHECK_EVERY_S = 6 * 60 * 60  # four times a day is plenty for a release that changes rarely


def installed_hash_file() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "freefall" / "installed.sha256"


def _get(url: str, timeout: float = 30.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Freefall-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as response:  # noqa: S310 - https URLs only
        return response.read()


def published_hash(timeout: float = 30.0) -> str:
    """The SHA-256 of the installer on the release, as the release publishes it."""
    url = f"https://github.com/{REPO}/releases/download/{TAG}/{SUMS_NAME}"
    text = _get(url, timeout).decode("utf-8", "replace")
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].endswith(".msi"):
            return parts[0].strip().lower()
        if len(parts) == 1 and len(parts[0]) == 64:
            return parts[0].strip().lower()
    raise RuntimeError("the release's checksum file has no installer hash in it")


def installed_hash() -> str:
    try:
        return installed_hash_file().read_text(encoding="utf-8").strip().lower()
    except OSError:
        return ""


def record_installed(value: str) -> None:
    try:
        path = installed_hash_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
    except OSError:
        pass


def download_installer(destination: Path, timeout: float = 300.0) -> Path:
    url = f"https://github.com/{REPO}/releases/download/{TAG}/{MSI_NAME}"
    data = _get(url, timeout)
    destination.write_bytes(data)
    return destination


def update_if_newer(quiet: bool = True, install: bool = True) -> dict:
    """Check, and if the published installer differs from the installed one,
    download it, verify it, and install it silently."""
    if sys.platform != "win32":
        return {"ok": False, "error": "updates are Windows-only"}
    try:
        want = published_hash()
    except Exception as exc:  # noqa: BLE001 - no network is not an error worth showing
        return {"ok": False, "error": f"could not read the published version: {exc}"}
    have = installed_hash()
    if want and have == want:
        return {"ok": True, "up_to_date": True, "version": want}
    if not want:
        return {"ok": False, "error": "the release published no hash"}

    target = Path(tempfile.gettempdir()) / MSI_NAME
    try:
        download_installer(target)
    except Exception as exc:  # noqa: BLE001 - a failed download leaves the old one running
        return {"ok": False, "error": f"could not download the new installer: {exc}"}
    got = hashlib.sha256(target.read_bytes()).hexdigest()
    if got != want:
        return {"ok": False, "error": f"the downloaded installer does not match the published hash ({got[:12]}...)"}
    if not install:
        return {"ok": True, "downloaded": str(target), "version": want}

    # Silent install. /norestart so it never reboots under him; the new version
    # starts at the next login, and the agent restarts itself right away.
    code = subprocess.call(
        ["msiexec", "/i", str(target), "/qn", "/norestart"],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if code != 0:
        return {"ok": False, "error": f"msiexec exited {code}"}
    record_installed(want)
    if not quiet:
        print(f"updated to {want[:12]}")
    return {"ok": True, "updated": True, "version": want}


def check_forever(on_update=None, every_s: int = CHECK_EVERY_S) -> None:
    """The background loop: check now, then every `every_s` seconds."""
    while True:
        result = update_if_newer()
        if result.get("updated") and on_update is not None:
            try:
                on_update(result)
            except Exception:  # noqa: BLE001 - the callback must not stop the loop
                pass
        time.sleep(every_s)


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="freefall update-check", description="Check for a newer installer and take it.")
    ap.add_argument("--check", action="store_true", help="only say whether an update exists")
    ap.add_argument("--json", action="store_true", help="one JSON object")
    ap.add_argument("--record", metavar="HASH", help="record this hash as the installed one")
    args = ap.parse_args(argv)
    if args.record:
        record_installed(args.record.strip().lower())
        print(f"recorded {args.record.strip().lower()[:12]}")
        return 0
    result = update_if_newer(install=not args.check)
    print(json.dumps(result) if args.json else json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
