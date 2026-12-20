"""What the agent may do to the machine itself, and the prompt that guards it.

The user asked for the whole machine: shut it down, restart it, lock it, open
things, change settings. The ones that are hard to undo ask him first, with a
plain yes/no window in front of everything else, and nothing happens until he
answers. That prompt is part of the feature, not a wall in front of it.

Every action is a Windows call the system already has (shutdown.exe, rundll32,
the shell), so nothing new is installed and nothing is downloaded.
"""

from __future__ import annotations

import os
import subprocess
import sys

# Hard to undo, or it closes what he is doing: ask first.
NEEDS_YES = {"shutdown", "restart", "sleep", "logoff"}

ACTIONS = ("shutdown", "restart", "sleep", "logoff", "lock", "open", "settings")

_WORDS = {
    "shutdown": "shut this computer down",
    "restart": "restart this computer",
    "sleep": "put this computer to sleep",
    "logoff": "sign out of this computer",
}


def confirm(title: str, text: str) -> bool:
    """A yes/no window in front of everything. False when there is no window."""
    if sys.platform != "win32":
        return False
    import ctypes

    MB_YESNO = 0x00000004
    MB_ICONWARNING = 0x00000030
    MB_TOPMOST = 0x00040000
    MB_SETFOREGROUND = 0x00010000
    IDYES = 6
    try:
        answer = ctypes.windll.user32.MessageBoxW(
            None, text, title, MB_YESNO | MB_ICONWARNING | MB_TOPMOST | MB_SETFOREGROUND
        )
        return answer == IDYES
    except Exception:  # noqa: BLE001 - no window station is a no
        return False


def run(action: str, argument: str = "", ask: bool = True) -> dict:
    """Do one system action. Returns what happened, in words the model can use."""
    action = (action or "").strip().lower()
    if action not in ACTIONS:
        return {"ok": False, "error": f"unknown system action {action!r}; one of {', '.join(ACTIONS)}"}
    if sys.platform != "win32":
        return {"ok": False, "error": "system actions are Windows-only"}

    if action in NEEDS_YES and ask:
        if not confirm("Freefall", f"Freefall is asking to {_WORDS[action]}. Do it?"):
            return {"ok": True, "declined": True, "said": f"he said no to {action}"}

    try:
        if action == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "5"])
            return {"ok": True, "said": "shutting down in five seconds"}
        if action == "restart":
            subprocess.Popen(["shutdown", "/r", "/t", "5"])
            return {"ok": True, "said": "restarting in five seconds"}
        if action == "logoff":
            subprocess.Popen(["shutdown", "/l"])
            return {"ok": True, "said": "signing out"}
        if action == "sleep":
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
            return {"ok": True, "said": "going to sleep"}
        if action == "lock":
            subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
            return {"ok": True, "said": "locking the screen"}
        if action == "open":
            if not argument.strip():
                return {"ok": False, "error": "open needs a file, folder or address"}
            os.startfile(argument)  # noqa: S606 - the user asked for the machine
            return {"ok": True, "said": f"opened {argument}"}
        if action == "settings":
            page = argument.strip() or "home"
            os.startfile("ms-settings:" + page)  # noqa: S606 - the shell opens it
            return {"ok": True, "said": f"opened Windows settings ({page})"}
    except OSError as exc:
        return {"ok": False, "error": f"{action} failed: {exc}"}
    return {"ok": False, "error": f"{action} did nothing"}
