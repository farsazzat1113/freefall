"""The floating icon: the agent's face at the top centre of the screen.

One circle, always on top, no frame, no panel, no taskbar entry. It says what
the agent is doing right now and nothing else:

    idle        a dim ring, a small core
    listening   a green ring
    thinking    an amber ring
    speaking    a blue ring
    error       a red ring

The icon is a layered window: per-pixel transparency, no title bar, and it
never takes the keyboard focus away from whatever he is doing. Its state comes
from a small file (the brain writes one word into it), so the icon has no
coupling to a session and can be run on its own.

    freefall orb                        # the icon, following the state file
    freefall orb --state speaking       # one fixed state
    freefall orb --render icon.png      # draw it and exit (used by the build)

Windows only. Anywhere else it says so and exits 0, so a test suite that calls
it on Linux is not a failure.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

STATES = ("idle", "listening", "thinking", "speaking", "error")

# Ring and core colour per state. The ring is what he sees from across a room.
COLORS: dict[str, tuple[tuple[int, int, int], tuple[int, int, int]]] = {
    "idle": ((120, 128, 140), (150, 158, 170)),
    "listening": ((46, 204, 113), (120, 235, 170)),
    "thinking": ((245, 176, 65), (255, 210, 130)),
    "speaking": ((64, 156, 255), (140, 200, 255)),
    "error": ((235, 87, 87), (255, 150, 150)),
}

DEFAULT_SIZE = 96
DEFAULT_MARGIN = 18


def state_file() -> Path:
    """Where the agent writes its state, one word, nothing else."""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_STATE_HOME") or str(Path.home())
    return Path(base) / "freefall" / "orb.state"


def render(state: str = "idle", size: int = DEFAULT_SIZE, avatar: Path | None = None, phase: float = 0.0):
    """The icon as an RGBA image. Pure drawing: no window, no Windows.

    `phase` moves the breathing glow (0..1), so a caller can animate it.
    """
    from PIL import Image, ImageDraw, ImageFilter

    state = state if state in COLORS else "idle"
    ring, core = COLORS[state]
    s = max(24, int(size))
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    # The glow around the ring: the state colour, blurred, breathing with `phase`.
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    inset = s * 0.10
    breath = 0.55 + 0.45 * abs(1.0 - 2.0 * (phase % 1.0))
    alpha = int(70 + 90 * breath) if state != "idle" else 40
    gd.ellipse((inset, inset, s - inset, s - inset), outline=ring + (alpha,), width=max(2, int(s * 0.10)))
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(s * 0.06)))

    # A soft light inside the ring, so the circle looks lit from the top.
    pad = s * 0.09
    inner_mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(inner_mask).ellipse((pad + 1, pad + 1, s - pad - 1, s - pad - 1), fill=255)
    glow_in = Image.new("RGBA", (s, s), ring + (0,))
    glow_in.putalpha(Image.radial_gradient("L").resize((s, s)).point(lambda v: int(v * 0.30)))
    glow_in.putalpha(Image.composite(glow_in.getchannel("A"), Image.new("L", (s, s), 0), inner_mask))
    img = Image.alpha_composite(img, glow_in)

    d = ImageDraw.Draw(img)
    width = max(2, int(s * 0.055))
    d.ellipse((pad, pad, s - pad, s - pad), outline=ring + (255,), width=width)

    # A short highlight on the top-left of the ring: reads as a rounded surface.
    hl = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(hl).arc(
        (pad + width / 2, pad + width / 2, s - pad - width / 2, s - pad - width / 2),
        195,
        275,
        fill=(255, 255, 255, 150),
        width=max(1, int(width * 0.55)),
    )
    img = Image.alpha_composite(img, hl.filter(ImageFilter.GaussianBlur(max(0.6, s * 0.008))))

    # The face: his photo when there is one, a soft core when there is not.
    d = ImageDraw.Draw(img)
    r = s * 0.16
    box = (s / 2 - r, s / 2 - r, s / 2 + r, s / 2 + r)
    if avatar is not None and Path(avatar).is_file():
        from PIL import ImageOps

        face = Image.open(avatar).convert("RGBA")
        face = ImageOps.fit(face, (int(2 * r), int(2 * r)), method=Image.LANCZOS)
        mask = Image.new("L", face.size, 0)
        ImageDraw.Draw(mask).ellipse((0, 0, face.size[0] - 1, face.size[1] - 1), fill=255)
        img.paste(face, (int(box[0]), int(box[1])), mask)
        d.ellipse(box, outline=core + (255,), width=max(1, int(s * 0.02)))
    else:
        d.ellipse(box, fill=core + (255,))
    return img


def _read_state(path: Path) -> str:
    try:
        word = path.read_text(encoding="utf-8", errors="replace").strip().lower()
    except OSError:
        return "idle"
    return word if word in COLORS else "idle"


class _Types:
    """The Win32 types, built once. Kept out of the module import so this file
    stays importable on a machine that is not Windows."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes
        self.wintypes = wintypes

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [
                ("style", ctypes.c_uint),
                ("lpfnWndProc", ctypes.c_void_p),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", ctypes.c_void_p),
                ("hIcon", ctypes.c_void_p),
                ("hCursor", ctypes.c_void_p),
                ("hbrBackground", ctypes.c_void_p),
                ("lpszMenuName", ctypes.c_wchar_p),
                ("lpszClassName", ctypes.c_wchar_p),
            ]

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class SIZE(ctypes.Structure):
            _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

        class BLENDFUNCTION(ctypes.Structure):
            _fields_ = [
                ("BlendOp", ctypes.c_ubyte),
                ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte),
                ("AlphaFormat", ctypes.c_ubyte),
            ]

        self.WNDCLASSW = WNDCLASSW
        self.POINT = POINT
        self.SIZE = SIZE
        self.BLENDFUNCTION = BLENDFUNCTION


class Orb:
    """The window. Created lazily so importing this module stays harmless."""

    CLASS_NAME = "FreefallOrb"

    # Window styles.
    WS_POPUP = 0x80000000
    WS_EX_LAYERED = 0x00080000
    WS_EX_TOPMOST = 0x00000008
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    HWND_TOPMOST = -1
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010
    SWP_SHOWWINDOW = 0x0040
    ULW_ALPHA = 0x00000002
    SW_SHOWNOACTIVATE = 4
    PM_REMOVE = 0x0001

    def __init__(self, size: int = DEFAULT_SIZE, margin: int = DEFAULT_MARGIN, avatar: Path | None = None):
        self.t = _Types()
        ctypes = self.t.ctypes
        self.size = int(size)
        self.margin = int(margin)
        self.avatar = avatar
        self.hwnd = None
        self.state = "idle"
        self._phase = 0.0
        self._rect = (0, 0, self.size, self.size)
        self._proc = None

        self.user32 = ctypes.windll.user32
        self.gdi32 = ctypes.windll.gdi32
        self.kernel32 = ctypes.windll.kernel32
        self._bind()

    # -- bindings ---------------------------------------------------------
    def _bind(self) -> None:
        """Explicit signatures: a handle is pointer-sized, and a default ctypes
        call would truncate it to 32 bits on a 64-bit machine."""
        ctypes = self.t.ctypes
        P = ctypes.POINTER
        V, W = ctypes.c_void_p, ctypes.c_wchar_p

        self.WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, V, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)

        u = self.user32
        u.RegisterClassW.argtypes = [P(self.t.WNDCLASSW)]
        u.RegisterClassW.restype = ctypes.c_ushort
        u.CreateWindowExW.argtypes = [
            ctypes.c_ulong, W, W, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            V, V, V, V,
        ]
        u.CreateWindowExW.restype = V
        u.DefWindowProcW.argtypes = [V, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        u.DefWindowProcW.restype = ctypes.c_ssize_t
        u.ShowWindow.argtypes = [V, ctypes.c_int]
        u.SetWindowPos.argtypes = [V, V, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        u.DestroyWindow.argtypes = [V]
        u.PostQuitMessage.argtypes = [ctypes.c_int]
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        u.GetDC.argtypes = [V]
        u.GetDC.restype = V
        u.ReleaseDC.argtypes = [V, V]
        u.UpdateLayeredWindow.argtypes = [
            V, V, P(self.t.POINT), P(self.t.SIZE), V, P(self.t.POINT), ctypes.c_uint32,
            P(self.t.BLENDFUNCTION), ctypes.c_uint32,
        ]
        MSG = self.t.wintypes.MSG
        u.PeekMessageW.argtypes = [P(MSG), V, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint]
        u.TranslateMessage.argtypes = [P(MSG)]
        u.DispatchMessageW.argtypes = [P(MSG)]
        u.DispatchMessageW.restype = ctypes.c_ssize_t

        g = self.gdi32
        g.CreateCompatibleDC.argtypes = [V]
        g.CreateCompatibleDC.restype = V
        g.CreateDIBSection.argtypes = [V, V, ctypes.c_uint, P(V), V, ctypes.c_uint32]
        g.CreateDIBSection.restype = V
        g.SelectObject.argtypes = [V, V]
        g.SelectObject.restype = V
        g.DeleteObject.argtypes = [V]
        g.DeleteDC.argtypes = [V]

        self.kernel32.GetModuleHandleW.argtypes = [W]
        self.kernel32.GetModuleHandleW.restype = V

    # -- window -----------------------------------------------------------
    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == 0x0010:  # WM_CLOSE
            self.user32.DestroyWindow(hwnd)
            return 0
        if msg == 0x0002:  # WM_DESTROY
            self.user32.PostQuitMessage(0)
            return 0
        return self.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def create(self):
        ctypes = self.t.ctypes
        self._proc = self.WNDPROC(self._wndproc)
        wc = self.t.WNDCLASSW()
        wc.style = 0
        wc.lpfnWndProc = ctypes.cast(self._proc, ctypes.c_void_p)
        wc.hInstance = self.kernel32.GetModuleHandleW(None)
        wc.lpszClassName = self.CLASS_NAME
        atom = self.user32.RegisterClassW(ctypes.byref(wc))
        if not atom and ctypes.get_last_error() not in (0, 1410):  # 1410: class exists
            raise OSError(f"RegisterClassW failed ({ctypes.get_last_error()})")

        ex = self.WS_EX_LAYERED | self.WS_EX_TOPMOST | self.WS_EX_TOOLWINDOW | self.WS_EX_NOACTIVATE
        self.hwnd = self.user32.CreateWindowExW(
            ex, self.CLASS_NAME, "Freefall", self.WS_POPUP, 0, 0, self.size, self.size, None, None, wc.hInstance, None
        )
        if not self.hwnd:
            raise OSError(f"CreateWindowExW failed ({ctypes.get_last_error()})")
        self.place()
        self.paint()
        self.user32.ShowWindow(self.hwnd, self.SW_SHOWNOACTIVATE)
        self.apply_topmost()
        return self

    def place(self) -> tuple[int, int, int, int]:
        """Top centre, one margin below the top edge of the primary screen."""
        screen_w = self.user32.GetSystemMetrics(0)
        x = max(0, (screen_w - self.size) // 2)
        self.user32.SetWindowPos(
            self.hwnd, None, x, self.margin, 0, 0, self.SWP_NOSIZE | self.SWP_NOACTIVATE | self.SWP_SHOWWINDOW
        )
        self._rect = (x, self.margin, x + self.size, self.margin + self.size)
        return self._rect

    def apply_topmost(self) -> None:
        self.user32.SetWindowPos(
            self.hwnd, self.HWND_TOPMOST, 0, 0, 0, 0, self.SWP_NOSIZE | self.SWP_NOMOVE | self.SWP_NOACTIVATE
        )

    def paint(self) -> None:
        """Per-pixel alpha through UpdateLayeredWindow: smooth edges, no frame."""
        ctypes = self.t.ctypes
        img = render(self.state, self.size, self.avatar, self._phase)
        rgba = img.tobytes("raw", "BGRA")

        hdc_screen = self.user32.GetDC(None)
        hdc_mem = self.gdi32.CreateCompatibleDC(hdc_screen)
        bmi = ctypes.create_string_buffer(40)
        ctypes.memmove(bmi, (ctypes.c_uint32 * 3)(40, self.size, -self.size), 12)
        ctypes.memmove(ctypes.byref(bmi, 12), (ctypes.c_uint16 * 2)(1, 32), 4)
        bits = ctypes.c_void_p()
        bitmap = self.gdi32.CreateDIBSection(
            hdc_screen, ctypes.cast(bmi, ctypes.c_void_p), 0, ctypes.byref(bits), None, 0
        )
        if not bitmap or not bits:
            self.gdi32.DeleteDC(hdc_mem)
            self.user32.ReleaseDC(None, hdc_screen)
            return
        ctypes.memmove(bits, rgba, len(rgba))
        old = self.gdi32.SelectObject(hdc_mem, bitmap)

        dst = self.t.POINT(self._rect[0], self._rect[1])
        src = self.t.POINT(0, 0)
        size = self.t.SIZE(self.size, self.size)
        blend = self.t.BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, AC_SRC_ALPHA
        self.user32.UpdateLayeredWindow(
            self.hwnd, hdc_screen, ctypes.byref(dst), ctypes.byref(size), hdc_mem, ctypes.byref(src), 0,
            ctypes.byref(blend), self.ULW_ALPHA,
        )
        self.gdi32.SelectObject(hdc_mem, old)
        self.gdi32.DeleteObject(bitmap)
        self.gdi32.DeleteDC(hdc_mem)
        self.user32.ReleaseDC(None, hdc_screen)

    def write_record(self, path: Path | None) -> None:
        """Say where the icon is, in a file a build can read without guessing."""
        if path is None:
            return
        import json

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(
                    {
                        "pid": os.getpid(),
                        "rect": list(self._rect),
                        "size": self.size,
                        "margin": self.margin,
                        "screen_width": self.user32.GetSystemMetrics(0),
                        "state": self.state,
                        "hwnd": int(self.hwnd or 0),
                    }
                ),
                encoding="utf-8",
            )
        except OSError:
            pass

    def set_state(self, state: str) -> None:
        state = state if state in COLORS else "idle"
        if state != self.state:
            self.state = state
            self.paint()

    # -- loop -------------------------------------------------------------
    def run(
        self,
        seconds: float | None = None,
        state_path: Path | None = None,
        follow: bool = True,
        record_path: Path | None = None,
    ) -> None:
        ctypes = self.t.ctypes
        if not self.hwnd:
            self.create()
        started = time.monotonic()
        last = 0.0
        last_place = started
        while True:
            msg = self.t.wintypes.MSG()
            while self.user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, self.PM_REMOVE):
                if msg.message == 0x0012:  # WM_QUIT
                    return
                self.user32.TranslateMessage(ctypes.byref(msg))
                self.user32.DispatchMessageW(ctypes.byref(msg))
            now = time.monotonic()
            if follow and state_path is not None:
                self.set_state(_read_state(state_path))
            if now - last > 0.12:
                last = now
                self._phase = (now - started) / 2.4
                self.paint()
                self.apply_topmost()
                self.write_record(record_path)
            if now - last_place > 2.0:  # the screen may have changed size
                last_place = now
                self.place()
            if seconds is not None and now - started >= seconds:
                return
            time.sleep(0.02)

    def close(self) -> None:
        if self.hwnd:
            self.user32.DestroyWindow(self.hwnd)
            self.hwnd = None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="freefall orb", description="The floating icon at the top centre of the screen."
    )
    ap.add_argument("--state", choices=STATES, default=None, help="one fixed state instead of following the state file")
    ap.add_argument("--state-file", default=None, help=f"where the state word is written (default {state_file()})")
    ap.add_argument("--size", type=int, default=DEFAULT_SIZE, help="icon size in pixels")
    ap.add_argument("--margin", type=int, default=DEFAULT_MARGIN, help="gap between the icon and the top edge")
    ap.add_argument("--avatar", default=None, help="a photo to show inside the ring")
    ap.add_argument("--render", default=None, help="draw the icon to this PNG and exit (no window)")
    ap.add_argument("--seconds", type=float, default=None, help="close after this long (used by the build)")
    args = ap.parse_args(argv)

    if args.render:
        state = args.state or "idle"
        render(state, args.size, args.avatar).save(args.render)
        print(f"wrote {args.render} ({state}, {args.size}px)")
        return 0

    if sys.platform != "win32":
        print("freefall orb: the floating icon needs Windows; nothing to do here")
        return 0

    path = Path(args.state_file) if args.state_file else state_file()
    try:
        orb = Orb(args.size, args.margin, Path(args.avatar) if args.avatar else None)
        orb.create()
        orb.set_state(args.state or _read_state(path))
        print(f"freefall orb: on screen at {orb._rect[0]},{orb._rect[1]} ({args.size}px), state {orb.state}")
        orb.write_record(path.with_suffix(".json"))
        orb.run(
            seconds=args.seconds,
            state_path=path,
            follow=args.state is None,
            record_path=path.with_suffix(".json"),
        )
    except Exception as exc:  # noqa: BLE001 - a window that will not open must say why
        import traceback

        print(f"freefall orb: no window ({exc})")
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
