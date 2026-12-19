"""The settings window: the model key, in one field.

The installed Python is python.org's embeddable build, which ships no Tk, so
the window is made with Win32 calls through ctypes, the same way the floating
icon is. It exists so a key can be replaced without a new build: Save writes
the key to %LOCALAPPDATA%\\freefall\\key.txt, which the agent reads at start
(see cli._key_from_install_folder), and the file is the user's own, never part
of the installer.

    freefall key            open the window
    freefall key --show     print where the key file is and whether one is set
    freefall key --clear    delete the key file
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

TITLE = "Freefall: the model key"
LABEL = "Paste your Gemini API key (aistudio.google.com, free, no card):"
HINT = "It is saved on this computer only, in your own AppData folder."
SAVED = "Saved. Freefall uses it the next time it starts."


def key_path() -> Path:
    """Where the key lives: the user's own folder, not the install folder."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "freefall" / "key.txt"


def read_key() -> str:
    try:
        return key_path().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def write_key(text: str) -> Path:
    path = key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")
    try:  # the file holds a secret: only this user may read it
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def clear_key() -> bool:
    try:
        key_path().unlink()
        return True
    except OSError:
        return False


def _run_window() -> int:
    """One small window: a label, the key field, Save and Cancel."""
    from ctypes import wintypes

    u = ctypes.windll.user32
    g = ctypes.windll.gdi32
    k = ctypes.windll.kernel32
    u.SetProcessDPIAware()

    WS_OVERLAPPED = 0x00000000
    WS_CAPTION = 0x00C00000
    WS_SYSMENU = 0x00080000
    WS_VISIBLE = 0x10000000
    WS_CHILD = 0x40000000
    WS_TABSTOP = 0x00010000
    WS_BORDER = 0x00800000
    ES_AUTOHSCROLL = 0x0080
    ES_PASSWORD = 0x0020
    SS_LEFT = 0x0000
    BS_PUSHBUTTON = 0x00000000
    BS_DEFPUSHBUTTON = 0x00000001
    SW_SHOW = 5
    WM_DESTROY = 0x0002
    WM_COMMAND = 0x0111
    WM_CLOSE = 0x0010
    WM_SETFONT = 0x0030
    BN_CLICKED = 0
    CW_USEDEFAULT = -2147483648
    DEFAULT_GUI_FONT = 17
    ID_EDIT = 1001
    ID_SAVE = 1002
    ID_CANCEL = 1003

    WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, wintypes.HWND, ctypes.c_uint, ctypes.c_ulonglong, ctypes.c_longlong)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", ctypes.c_uint),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    hinst = k.GetModuleHandleW(None)
    state = {"saved": False, "hwnd": None, "edit": None}

    def proc(hwnd, msg, wparam, lparam):
        if msg == WM_COMMAND:
            ident = wparam & 0xFFFF
            if ident == ID_SAVE:
                length = u.GetWindowTextLengthW(state["edit"])
                buf = ctypes.create_unicode_buffer(length + 1)
                u.GetWindowTextW(state["edit"], buf, length + 1)
                text = buf.value.strip()
                if text:
                    write_key(text)
                    os.environ["GEMINI_API_KEY"] = text
                    state["saved"] = True
                    u.MessageBoxW(hwnd, SAVED, TITLE, 0x40)
                u.DestroyWindow(hwnd)
                return 0
            if ident == ID_CANCEL:
                u.DestroyWindow(hwnd)
                return 0
        if msg == WM_CLOSE:
            u.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            u.PostQuitMessage(0)
            return 0
        return u.DefWindowProcW(hwnd, msg, wparam, lparam)

    wndproc = WNDPROC(proc)
    cls = WNDCLASSW()
    cls.lpfnWndProc = wndproc
    cls.hInstance = hinst
    cls.hCursor = u.LoadCursorW(None, 32512)  # IDC_ARROW
    cls.hbrBackground = g.GetStockObject(5)  # COLOR_WINDOW
    cls.lpszClassName = "FreefallSettings"
    if not u.RegisterClassW(ctypes.byref(cls)):
        raise OSError("the window class was not registered")

    width, height = 560, 210
    style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_VISIBLE
    hwnd = u.CreateWindowExW(0, "FreefallSettings", TITLE, style, CW_USEDEFAULT, CW_USEDEFAULT,
                             width, height, None, None, hinst, None)
    if not hwnd:
        raise OSError("the window was not created")
    state["hwnd"] = hwnd
    font = g.GetStockObject(DEFAULT_GUI_FONT)

    def child(cls_name, text, cstyle, x, y, w, h, ident=0):
        handle = u.CreateWindowExW(0, cls_name, text, WS_CHILD | WS_VISIBLE | cstyle, x, y, w, h,
                                   hwnd, ident, hinst, None)
        u.SendMessageW(handle, WM_SETFONT, font, 1)
        return handle

    child("Static", LABEL, SS_LEFT, 16, 16, width - 40, 20)
    state["edit"] = child("Edit", read_key(), ES_AUTOHSCROLL | ES_PASSWORD | WS_BORDER | WS_TABSTOP,
                          16, 44, width - 48, 26, ID_EDIT)
    child("Static", HINT, SS_LEFT, 16, 78, width - 40, 20)
    child("Button", "Save", BS_DEFPUSHBUTTON | WS_TABSTOP, width - 220, 120, 90, 30, ID_SAVE)
    child("Button", "Cancel", BS_PUSHBUTTON | WS_TABSTOP, width - 120, 120, 90, 30, ID_CANCEL)

    u.ShowWindow(hwnd, SW_SHOW)
    u.SetForegroundWindow(hwnd)
    u.SetFocus(state["edit"])

    msg = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u.TranslateMessage(ctypes.byref(msg))
        u.DispatchMessageW(ctypes.byref(msg))
    return 0 if state["saved"] else 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--show" in args:
        key = read_key()
        print(f"key file: {key_path()}")
        print("a key is set" if key else "no key is set")
        return 0
    if "--clear" in args:
        print("key removed" if clear_key() else "there was no key to remove")
        return 0
    if sys.platform != "win32":
        print(f"freefall key: the settings window needs Windows; the key file is {key_path()}")
        return 0
    return _run_window()


if __name__ == "__main__":
    raise SystemExit(main())
