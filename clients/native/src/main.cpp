// The floating icon, as a native Windows program.
//
// This is the first piece of Freefall written in C++: no Python, no runtime to
// install, one .exe. It draws the same ring the Python icon draws, at the same
// place (top centre), as a layered, topmost, no-activate window, and it writes
// the same record file the build and the Python side read:
//
//   %LOCALAPPDATA%\freefall\orb.json  {"pid":..,"rect":[l,t,r,b],"size":96,
//                                      "margin":18,"screen_width":1024,
//                                      "state":"listening","hwnd":1234}
//
// and it follows the same state word file the brain writes:
//
//   %LOCALAPPDATA%\freefall\orb.state  idle | listening | thinking | speaking | error
//
//   freefall-orb.exe [--size 96] [--margin 18] [--state listening]
//                    [--seconds 8] [--record PATH] [--state-file PATH]
//
// --seconds is for the build: draw for that long, then exit 0. Without it the
// icon stays until the session ends (or the process is stopped).
//
// Build: cmake -B build -A x64 && cmake --build build --config Release

#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN

#include <windows.h>

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

namespace {

const wchar_t *kClassName = L"FreefallNativeOrb";
const wchar_t *kTitle = L"Freefall";

struct Options {
  int size = 96;
  int margin = 18;
  double seconds = -1.0;  // < 0: run until stopped
  std::wstring state;     // one fixed state, empty: follow the state file
  std::wstring record;    // empty: default next to the state file
  std::wstring state_file;
};

std::wstring env_dir() {
  wchar_t buffer[MAX_PATH * 2];
  DWORD n = GetEnvironmentVariableW(L"LOCALAPPDATA", buffer, MAX_PATH * 2);
  std::wstring dir = (n > 0 && n < MAX_PATH * 2) ? std::wstring(buffer, n) : std::wstring(L".");
  dir += L"\\freefall";
  CreateDirectoryW(dir.c_str(), nullptr);
  return dir;
}

std::wstring default_state_file() { return env_dir() + L"\\orb.state"; }

std::wstring record_from_state(const std::wstring &state_file) {
  std::wstring path = state_file;
  size_t dot = path.find_last_of(L'.');
  size_t slash = path.find_last_of(L"\\/");
  if (dot != std::wstring::npos && (slash == std::wstring::npos || dot > slash)) {
    path = path.substr(0, dot);
  }
  return path + L".json";
}

std::string narrow(const std::wstring &wide) {
  if (wide.empty()) return std::string();
  int need = WideCharToMultiByte(CP_UTF8, 0, wide.c_str(), (int)wide.size(), nullptr, 0, nullptr, nullptr);
  std::string out((size_t)need, '\0');
  WideCharToMultiByte(CP_UTF8, 0, wide.c_str(), (int)wide.size(), &out[0], need, nullptr, nullptr);
  return out;
}

std::wstring read_state(const std::wstring &path) {
  HANDLE f = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                         OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (f == INVALID_HANDLE_VALUE) return L"idle";
  char buffer[64] = {0};
  DWORD got = 0;
  ReadFile(f, buffer, sizeof(buffer) - 1, &got, nullptr);
  CloseHandle(f);
  std::wstring word;
  for (DWORD i = 0; i < got; ++i) {
    char c = buffer[i];
    if (c == ' ' || c == '\r' || c == '\n' || c == '\t') continue;
    word.push_back((wchar_t)c);
  }
  if (word == L"listening" || word == L"thinking" || word == L"speaking" || word == L"error" || word == L"idle") {
    return word;
  }
  return L"idle";
}

void write_text(const std::wstring &path, const std::string &text) {
  HANDLE f = CreateFileW(path.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS,
                         FILE_ATTRIBUTE_NORMAL, nullptr);
  if (f == INVALID_HANDLE_VALUE) return;
  DWORD written = 0;
  WriteFile(f, text.data(), (DWORD)text.size(), &written, nullptr);
  CloseHandle(f);
}

// One ring colour per state, the same palette the Python icon uses.
COLORREF colour_for(const std::wstring &state, BYTE *r, BYTE *g, BYTE *b) {
  if (state == L"listening") { *r = 74; *g = 222; *b = 128; return RGB(74, 222, 128); }
  if (state == L"thinking") { *r = 250; *g = 204; *b = 21; return RGB(250, 204, 21); }
  if (state == L"speaking") { *r = 96; *g = 165; *b = 250; return RGB(96, 165, 250); }
  if (state == L"error") { *r = 248; *g = 113; *b = 113; return RGB(248, 113, 113); }
  *r = 226; *g = 232; *b = 240;
  return RGB(226, 232, 240);
}

struct Orb {
  int size = 96;
  int margin = 18;
  int left = 0;
  int top = 0;
  HWND hwnd = nullptr;
  std::wstring state = L"idle";
  double phase = 0.0;
  HDC screen = nullptr;
  HDC memory = nullptr;
  HBITMAP bitmap = nullptr;
  void *bits = nullptr;
};

bool create_surface(Orb *orb) {
  orb->screen = GetDC(nullptr);
  if (!orb->screen) return false;
  orb->memory = CreateCompatibleDC(orb->screen);
  if (!orb->memory) return false;
  BITMAPINFO info;
  ZeroMemory(&info, sizeof(info));
  info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
  info.bmiHeader.biWidth = orb->size;
  info.bmiHeader.biHeight = -orb->size;  // top-down
  info.bmiHeader.biPlanes = 1;
  info.bmiHeader.biBitCount = 32;
  info.bmiHeader.biCompression = BI_RGB;
  void *bits = nullptr;
  orb->bitmap = CreateDIBSection(orb->screen, &info, DIB_RGB_COLORS, &bits, nullptr, 0);
  if (!orb->bitmap || !bits) return false;
  orb->bits = bits;
  SelectObject(orb->memory, orb->bitmap);
  return true;
}

void place(Orb *orb) {
  int screen_w = GetSystemMetrics(SM_CXSCREEN);
  orb->left = (screen_w - orb->size) / 2;
  if (orb->left < 0) orb->left = 0;
  orb->top = orb->margin;
}

void paint(Orb *orb) {
  BYTE r = 0, g = 0, b = 0;
  colour_for(orb->state, &r, &g, &b);
  const double cx = orb->size / 2.0;
  const double cy = orb->size / 2.0;
  const double outer = orb->size * 0.46;
  const double inner = orb->size * 0.30;
  const double pulse = 0.5 + 0.5 * std::sin(orb->phase);
  auto *pixels = static_cast<unsigned char *>(orb->bits);
  for (int y = 0; y < orb->size; ++y) {
    for (int x = 0; x < orb->size; ++x) {
      double dx = x + 0.5 - cx;
      double dy = y + 0.5 - cy;
      double d = std::sqrt(dx * dx + dy * dy);
      double alpha = 0.0;
      if (d <= outer && d >= inner) {
        // the ring, brighter in the middle of its band
        double t = (d - inner) / (outer - inner);
        double band = 1.0 - std::fabs(t - 0.5) * 2.0;
        alpha = 0.55 + 0.45 * band;
      } else if (d < inner) {
        // a soft disc inside, breathing
        alpha = 0.12 + 0.18 * pulse * (1.0 - d / inner);
      } else if (d < outer + orb->size * 0.06) {
        // a faint halo outside
        double t = (d - outer) / (orb->size * 0.06);
        alpha = 0.18 * (1.0 - t);
      }
      if (alpha < 0.0) alpha = 0.0;
      if (alpha > 1.0) alpha = 1.0;
      unsigned char *p = pixels + (y * orb->size + x) * 4;
      p[0] = static_cast<unsigned char>(b * alpha);  // BGRA, premultiplied
      p[1] = static_cast<unsigned char>(g * alpha);
      p[2] = static_cast<unsigned char>(r * alpha);
      p[3] = static_cast<unsigned char>(alpha * 255.0);
    }
  }
  POINT dst{orb->left, orb->top};
  POINT src{0, 0};
  SIZE size{orb->size, orb->size};
  BLENDFUNCTION blend{AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
  UpdateLayeredWindow(orb->hwnd, orb->screen, &dst, &size, orb->memory, &src, 0, &blend, ULW_ALPHA);
}

void write_record(const Orb *orb, const std::wstring &path) {
  char buffer[512];
  std::snprintf(buffer, sizeof(buffer),
                "{\"pid\":%lu,\"rect\":[%d,%d,%d,%d],\"size\":%d,\"margin\":%d,"
                "\"screen_width\":%d,\"state\":\"%s\",\"hwnd\":%lld}",
                (unsigned long)GetCurrentProcessId(), orb->left, orb->top, orb->left + orb->size,
                orb->top + orb->size, orb->size, orb->margin, GetSystemMetrics(SM_CXSCREEN),
                narrow(orb->state).c_str(), (long long)(intptr_t)orb->hwnd);
  write_text(path, buffer);
}

LRESULT CALLBACK window_proc(HWND hwnd, UINT message, WPARAM wparam, LPARAM lparam) {
  if (message == WM_DESTROY) {
    PostQuitMessage(0);
    return 0;
  }
  if (message == WM_CLOSE) {
    DestroyWindow(hwnd);
    return 0;
  }
  return DefWindowProcW(hwnd, message, wparam, lparam);
}

bool create_window(Orb *orb) {
  WNDCLASSEXW cls;
  ZeroMemory(&cls, sizeof(cls));
  cls.cbSize = sizeof(cls);
  cls.lpfnWndProc = window_proc;
  cls.hInstance = GetModuleHandleW(nullptr);
  cls.hCursor = LoadCursorW(nullptr, IDC_ARROW);
  cls.lpszClassName = kClassName;
  if (!RegisterClassExW(&cls)) {
    if (GetLastError() != ERROR_CLASS_ALREADY_EXISTS) return false;
  }
  DWORD ex_style = WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE;
  place(orb);
  orb->hwnd = CreateWindowExW(ex_style, kClassName, kTitle, WS_POPUP, orb->left, orb->top, orb->size,
                              orb->size, nullptr, nullptr, cls.hInstance, nullptr);
  if (!orb->hwnd) return false;
  ShowWindow(orb->hwnd, SW_SHOWNOACTIVATE);
  SetWindowPos(orb->hwnd, HWND_TOPMOST, orb->left, orb->top, orb->size, orb->size, SWP_NOACTIVATE);
  return true;
}

bool parse(int argc, wchar_t **argv, Options *out) {
  for (int i = 1; i < argc; ++i) {
    std::wstring arg = argv[i];
    auto next = [&](std::wstring *value) -> bool {
      if (i + 1 >= argc) return false;
      *value = argv[++i];
      return true;
    };
    std::wstring value;
    if (arg == L"--size" && next(&value)) {
      out->size = _wtoi(value.c_str());
      if (out->size < 24 || out->size > 512) out->size = 96;
    } else if (arg == L"--margin" && next(&value)) {
      out->margin = _wtoi(value.c_str());
    } else if (arg == L"--seconds" && next(&value)) {
      out->seconds = _wtof(value.c_str());
    } else if (arg == L"--state" && next(&value)) {
      out->state = value;
    } else if (arg == L"--record" && next(&value)) {
      out->record = value;
    } else if (arg == L"--state-file" && next(&value)) {
      out->state_file = value;
    } else if (arg == L"--help" || arg == L"-h") {
      std::printf(
          "freefall-orb: the floating icon, native\n"
          "  --size N        icon size in pixels (default 96)\n"
          "  --margin N      gap from the top edge (default 18)\n"
          "  --state WORD    one fixed state instead of following the state file\n"
          "  --seconds N     draw for N seconds, then exit (the build uses this)\n"
          "  --record PATH   where to write the record (default: next to the state file)\n");
      return false;
    }
  }
  if (out->state_file.empty()) out->state_file = default_state_file();
  if (out->record.empty()) out->record = record_from_state(out->state_file);
  return true;
}

}  // namespace

int wmain(int argc, wchar_t **argv) {
  SetProcessDPIAware();
  Options options;
  if (!parse(argc, argv, &options)) return 0;

  Orb orb;
  orb.size = options.size;
  orb.margin = options.margin;
  orb.state = options.state.empty() ? read_state(options.state_file) : options.state;

  if (!create_window(&orb)) {
    std::printf("freefall-orb: no window (%lu)\n", (unsigned long)GetLastError());
    return 1;
  }
  if (!create_surface(&orb)) {
    std::printf("freefall-orb: no surface (%lu)\n", (unsigned long)GetLastError());
    return 1;
  }
  paint(&orb);
  write_record(&orb, options.record);
  std::printf("freefall-orb: on screen at %d,%d (%dpx), state %s\n", orb.left, orb.top, orb.size,
              narrow(orb.state).c_str());

  LARGE_INTEGER frequency, started, now;
  QueryPerformanceFrequency(&frequency);
  QueryPerformanceCounter(&started);
  ULONGLONG last_paint = 0;
  ULONGLONG last_record = 0;
  ULONGLONG last_place = 0;

  for (;;) {
    MSG message;
    while (PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) {
      if (message.message == WM_QUIT) return 0;
      TranslateMessage(&message);
      DispatchMessageW(&message);
    }
    QueryPerformanceCounter(&now);
    double elapsed = double(now.QuadPart - started.QuadPart) / double(frequency.QuadPart);
    ULONGLONG millis = GetTickCount64();
    if (options.state.empty()) {
      std::wstring word = read_state(options.state_file);
      if (word != orb.state) {
        orb.state = word;
        paint(&orb);
        write_record(&orb, options.record);
      }
    }
    if (millis - last_paint > 120) {
      last_paint = millis;
      orb.phase += 0.26;
      paint(&orb);
    }
    if (millis - last_record > 1000) {
      last_record = millis;
      write_record(&orb, options.record);
    }
    if (millis - last_place > 2000) {
      last_place = millis;
      place(&orb);
      SetWindowPos(orb.hwnd, HWND_TOPMOST, orb.left, orb.top, orb.size, orb.size, SWP_NOACTIVATE);
    }
    if (options.seconds >= 0.0 && elapsed >= options.seconds) return 0;
    Sleep(15);
  }
}
