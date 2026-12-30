# FreeFall for iPhone: how the pieces fit

FreeFall is our own copy of [walidboulanouar/freefall](https://github.com/walidboulanouar/freefall) (MIT), rebuilt as a native iPhone app. Nothing here is a web page in a wrapper: the app is SwiftUI, the screens are native, the data lives on the phone.

## Three parts

1. **The app** (`ios/FreeFall`) — SwiftUI, sandboxed, installed by the user with their own free Apple ID.
2. **The runner** (`ios/runner`, in progress) — a signed XCTest bundle that iOS allows to see and touch the screen. The app talks to it over loopback only: `http://127.0.0.1:8100/ff/...`.
3. **The brain** (`worker.js`, deployed as a Cloudflare Worker) — holds the model key server side. The phone never carries a key and never calls a paid API directly.

## Why a runner at all

iOS does not let one app read another app's screen or tap its buttons. That is a platform rule, not a bug in FreeFall. The one supported way to do it off the App Store is a signed UI-test bundle (the same mechanism WebDriverAgent and Pallas use), installed next to the app with Developer Mode on. The app itself stays inside the sandbox; the runner does the looking and the touching.

If the runner is not installed, the app still works: chat, memory, tasks, skills, settings and history are all local. Only the "control other apps" part needs the runner, and the app says so plainly instead of pretending.

## Local first

- **SwiftData** stores tasks, steps, memory entries, chat history and settings on the device.
- Offline, the app shows what it already has and queues new steps. It does not show a dead screen.
- Pruning keeps storage bounded: 50 steps per task, 200 memory entries in total.
- Network calls go to two places only: the Cloudflare Worker for the model, and `127.0.0.1` for the runner.

## Loopback contract (runner)

| Method | Path | Body | Answer |
| --- | --- | --- | --- |
| GET | `/ff/status` | — | `{ready, screen, note}` |
| POST | `/ff/activate` | `{bundleId}` | `{ok}` |
| POST | `/ff/tap` | `{x, y}` in 375x667 space | `{ok}` |
| POST | `/ff/swipe` | `{x1,y1,x2,y2,duration}` | `{ok}` |
| POST | `/ff/type` | `{text}` | `{ok}` |
| POST | `/ff/key` | `{name}` | `{ok}` |
| GET | `/screenshot` | — | PNG |
| GET | `/source` | — | accessibility tree as JSON |

Coordinates are always given in iPhone SE space (375 x 667) and scaled by the runner, so the app never needs to know the screen it is running on.

## Permissions

Every permission is requested in context, when the feature is first used, never in a wall at launch: microphone and speech for talking to it, contacts for names, calendar for events, photos for screenshots, notifications for reminders, and Shortcuts for actions the user starts from outside the app. Each one can be refused and the rest of the app keeps working.

## Builds

- `.github/workflows/ios.yml` and `codemagic.yaml` both build the same unsigned `.ipa` on a free macOS runner, print its SHA-256, and upload it as an artifact.
- No credentials are involved: no certificates, no provisioning profiles, no keys. The phone signs the app with the user's own free Apple ID through SideStore.
- Signing and installing happen on the phone, never in CI.
