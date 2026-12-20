"""Saying the answer out loud, with the voice Windows already has.

No key, no download, no install: System.Speech is part of Windows. The text
reaches PowerShell as one quoted string with every single quote doubled, so
nothing inside an answer can be read as code.

It is off unless FREEFALL_SPEAK=1, which the one-file build sets, so other
builds keep their behaviour.
"""

from __future__ import annotations

import os
import subprocess
import sys


def available() -> bool:
    return sys.platform == "win32" and os.environ.get("FREEFALL_SPEAK") == "1"


def _ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def speak(text: str) -> None:
    """Say it on the machine's own speakers, without blocking the run."""
    body = " ".join((text or "").split())
    if not body or not available():
        return
    print(f"speaking: {body[:80]}", flush=True)
    script = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$s.Speak({_ps_quote(body)});"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            creationflags=flags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass
