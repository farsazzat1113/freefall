"""Sound on Windows with nothing but the standard library.

The MSI ships the brain with the on-device speech extra but not the optional
`sounddevice` package, so `freefall run --voice` could not open a microphone on
the machine he actually has, and nothing played the agent's voice at all. This
module is the fallback for both directions:

    Microphone   waveIn, 16-bit mono, the format the speech pipeline wants
    Speaker      waveOut-free playback through winsound, in one-second blocks
    devices()    what Windows says is plugged in, for `freefall doctor` and the build

Nothing here downloads anything, and every failure says which call failed, so a
machine with no microphone is a clear message rather than a silence.
"""

from __future__ import annotations

import io
import queue
import struct
import sys
import threading
import time
import wave

WAVE_FORMAT_PCM = 1


def available() -> bool:
    return sys.platform == "win32"


def pcm_to_wav(pcm: bytes, rate: int = 24000, channels: int = 1) -> bytes:
    """A RIFF/WAVE file in memory: what winsound and every player wants."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def _wintypes():
    import ctypes
    from ctypes import wintypes

    class WAVEFORMATEX(ctypes.Structure):
        _fields_ = [
            ("wFormatTag", ctypes.c_ushort),
            ("nChannels", ctypes.c_ushort),
            ("nSamplesPerSec", ctypes.c_uint32),
            ("nAvgBytesPerSec", ctypes.c_uint32),
            ("nBlockAlign", ctypes.c_ushort),
            ("wBitsPerSample", ctypes.c_ushort),
            ("cbSize", ctypes.c_ushort),
        ]

    class WAVEINCAPSW(ctypes.Structure):
        _fields_ = [
            ("wMid", ctypes.c_ushort),
            ("wPid", ctypes.c_ushort),
            ("vDriverVersion", ctypes.c_uint32),
            ("szPname", ctypes.c_wchar * 32),
            ("dwFormats", ctypes.c_uint32),
            ("wChannels", ctypes.c_ushort),
            ("wReserved1", ctypes.c_ushort),
        ]

    class WAVEOUTCAPSW(ctypes.Structure):
        _fields_ = [
            ("wMid", ctypes.c_ushort),
            ("wPid", ctypes.c_ushort),
            ("vDriverVersion", ctypes.c_uint32),
            ("szPname", ctypes.c_wchar * 32),
            ("dwFormats", ctypes.c_uint32),
            ("wChannels", ctypes.c_ushort),
            ("wReserved1", ctypes.c_ushort),
            ("dwSupport", ctypes.c_uint32),
        ]

    class WAVEHDR(ctypes.Structure):
        _fields_ = [
            ("lpData", ctypes.c_void_p),
            ("dwBufferLength", ctypes.c_uint32),
            ("dwBytesRecorded", ctypes.c_uint32),
            ("dwUser", ctypes.c_size_t),
            ("dwFlags", ctypes.c_uint32),
            ("dwLoops", ctypes.c_uint32),
            ("lpNext", ctypes.c_void_p),
            ("reserved", ctypes.c_size_t),
        ]

    return ctypes, wintypes, WAVEFORMATEX, WAVEINCAPSW, WAVEOUTCAPSW, WAVEHDR


def devices() -> dict[str, list[str]]:
    """The capture and playback devices Windows reports, by name."""
    out: dict[str, list[str]] = {"microphones": [], "speakers": []}
    if not available():
        return out
    ctypes, _, _, WAVEINCAPSW, WAVEOUTCAPSW, _ = _wintypes()
    winmm = ctypes.windll.winmm
    try:
        n = winmm.waveInGetNumDevs()
        for i in range(n):
            caps = WAVEINCAPSW()
            if winmm.waveInGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
                out["microphones"].append(caps.szPname)
        n = winmm.waveOutGetNumDevs()
        for i in range(n):
            caps = WAVEOUTCAPSW()
            if winmm.waveOutGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
                out["speakers"].append(caps.szPname)
    except Exception:  # noqa: BLE001 - a machine without winmm is not an error here
        pass
    return out


class Microphone:
    """waveIn capture: 16-bit mono at `rate`, read in whole chunks.

    `read(nbytes)` blocks until that many bytes are ready, so the caller can
    stay synchronous and the audio pipeline can stay as it is.
    """

    CALLBACK_FUNCTION = 0x00030000
    WIM_DATA = 0x3C0
    WHDR_DONE = 0x00000001
    BUFFERS = 4

    def __init__(self, rate: int = 16000, chunk_ms: int = 100):
        if not available():
            raise RuntimeError("the microphone is Windows-only here")
        ctypes, wintypes, WAVEFORMATEX, *_rest, WAVEHDR = _wintypes()
        self.ctypes = ctypes
        self.WAVEHDR = WAVEHDR
        self.rate = int(rate)
        self.chunk_bytes = max(2, int(self.rate * chunk_ms / 1000) * 2)
        self.winmm = ctypes.windll.winmm
        self._q: queue.Queue[bytes] = queue.Queue()
        self._buffers: list[object] = []
        self._headers: list[object] = []
        self._handle = ctypes.c_void_p()
        self._open = False

        fmt = WAVEFORMATEX()
        fmt.wFormatTag = WAVE_FORMAT_PCM
        fmt.nChannels = 1
        fmt.nSamplesPerSec = self.rate
        fmt.wBitsPerSample = 16
        fmt.nBlockAlign = 2
        fmt.nAvgBytesPerSec = self.rate * 2
        fmt.cbSize = 0

        self._cb_type = ctypes.WINFUNCTYPE(
            None, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t
        )
        self._cb = self._cb_type(self._on_data)

        winmm = self.winmm
        winmm.waveInOpen.argtypes = [
            ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint, ctypes.POINTER(WAVEFORMATEX),
            self._cb_type, ctypes.c_size_t, ctypes.c_uint,
        ]
        winmm.waveInOpen.restype = ctypes.c_uint
        winmm.waveInPrepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), ctypes.c_uint]
        winmm.waveInAddBuffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), ctypes.c_uint]
        winmm.waveInStart.argtypes = [ctypes.c_void_p]
        winmm.waveInStop.argtypes = [ctypes.c_void_p]
        winmm.waveInReset.argtypes = [ctypes.c_void_p]
        winmm.waveInUnprepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), ctypes.c_uint]
        winmm.waveInClose.argtypes = [ctypes.c_void_p]

        err = winmm.waveInOpen(
            ctypes.byref(self._handle), 0xFFFFFFFF, ctypes.byref(fmt), self._cb, 0, self.CALLBACK_FUNCTION
        )
        if err != 0:
            raise RuntimeError(f"waveInOpen failed ({err}): no microphone Windows can open")
        self._open = True

        for _ in range(self.BUFFERS):
            buf = ctypes.create_string_buffer(self.chunk_bytes)
            hdr = WAVEHDR()
            hdr.lpData = ctypes.cast(buf, ctypes.c_void_p)
            hdr.dwBufferLength = self.chunk_bytes
            winmm.waveInPrepareHeader(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            winmm.waveInAddBuffer(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            self._buffers.append(buf)
            self._headers.append(hdr)
        err = winmm.waveInStart(self._handle)
        if err != 0:
            self.close()
            raise RuntimeError(f"waveInStart failed ({err})")

    def _on_data(self, handle, msg, instance, param1, param2):
        if msg != self.WIM_DATA:
            return
        hdr = self.WAVEHDR.from_address(param1)
        try:
            data = self.ctypes.string_at(hdr.lpData, hdr.dwBytesRecorded)
            if data:
                self._q.put_nowait(data)
        finally:
            hdr.dwBytesRecorded = 0
            hdr.dwFlags = 0
            self.winmm.waveInAddBuffer(self._handle, self.ctypes.byref(hdr), self.ctypes.sizeof(hdr))

    def read(self, nbytes: int) -> bytes:
        """Exactly `nbytes` of PCM, or fewer if the microphone stops."""
        parts: list[bytes] = []
        have = 0
        while have < nbytes:
            try:
                part = self._q.get(timeout=5.0)
            except queue.Empty:
                break
            parts.append(part)
            have += len(part)
        return b"".join(parts)[:nbytes]

    def close(self) -> None:
        if not self._open:
            return
        self._open = False
        try:
            self.winmm.waveInStop(self._handle)
            self.winmm.waveInReset(self._handle)
            for hdr in self._headers:
                self.winmm.waveInUnprepareHeader(self._handle, self.ctypes.byref(hdr), self.ctypes.sizeof(hdr))
            self.winmm.waveInClose(self._handle)
        except Exception:  # noqa: BLE001 - closing twice is not an error
            pass

    def __enter__(self) -> "Microphone":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


class Speaker:
    """The agent's voice, out loud, in one-second blocks.

    `feed()` takes PCM16 mono at `rate` as it arrives; a background thread plays
    the blocks in order with winsound, so the model can keep streaming while the
    first second is already audible. `flush()` plays what is left.
    """

    BLOCK_S = 1.0

    def __init__(self, rate: int = 24000):
        if not available():
            raise RuntimeError("playback is Windows-only here")
        import winsound

        self._winsound = winsound
        self.rate = int(rate)
        self.block_bytes = max(2, int(self.rate * self.BLOCK_S) * 2)
        self._q: queue.Queue[bytes | None] = queue.Queue()
        self._buf = bytearray()
        self._keepalive: list[bytes] = []
        self._thread = threading.Thread(target=self._run, name="freefall-speaker", daemon=True)
        self._thread.start()
        self.played_bytes = 0

    def feed(self, pcm: bytes) -> None:
        self._buf.extend(pcm)
        while len(self._buf) >= self.block_bytes:
            block = bytes(self._buf[: self.block_bytes])
            del self._buf[: self.block_bytes]
            self._q.put(block)

    def _run(self) -> None:
        while True:
            block = self._q.get()
            if block is None:
                return
            wav = pcm_to_wav(block, self.rate)
            self._keepalive = [wav]
            try:
                self._winsound.PlaySound(wav, self._winsound.SND_MEMORY | self._winsound.SND_SYNC)
                self.played_bytes += len(block)
            except Exception:  # noqa: BLE001 - no sound card is not a crash
                pass

    def flush(self) -> None:
        if self._buf:
            self._q.put(bytes(self._buf))
            self._buf.clear()
        # Let the thread drain what is queued before returning.
        deadline = time.monotonic() + 30.0
        while not self._q.empty() and time.monotonic() < deadline:
            time.sleep(0.05)

    def close(self) -> None:
        self.flush()
        self._q.put(None)
        self._thread.join(timeout=5.0)

    def __enter__(self) -> "Speaker":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def play_once(pcm: bytes, rate: int = 24000) -> bool:
    """Play one finished piece of audio and wait for it. False if it cannot."""
    if not available():
        return False
    import winsound

    try:
        winsound.PlaySound(pcm_to_wav(pcm, rate), winsound.SND_MEMORY | winsound.SND_SYNC)
        return True
    except Exception:  # noqa: BLE001 - no sound card is not a crash
        return False


def sine(seconds: float = 1.0, rate: int = 24000, hz: float = 440.0) -> bytes:
    """A test tone: the build uses it to prove a sound card is really there."""
    import math

    n = int(seconds * rate)
    frames = bytearray()
    for i in range(n):
        frames += struct.pack("<h", int(12000 * math.sin(2 * math.pi * hz * i / rate)))
    return bytes(frames)
