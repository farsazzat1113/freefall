# FreeFall for iPhone — what moves, what changes, what cannot

Upstream: https://github.com/walidboulanouar/freefall (MIT). This is a port, not a
rewrite, and it stays honest about which piece is which.

Four decisions are used for every component:

- **A — reused directly**: the original code runs as it is.
- **B — reimplemented in Swift**: the behaviour is rebuilt natively.
- **C — backend-mediated**: the original component runs on our own Worker.
- **D — unavailable on iOS**: Apple's rules do not allow it; the closest allowed
  thing is named.

| Upstream component | What it does | iOS decision | Notes |
| --- | --- | --- | --- |
| `cli.py` brain loop | plans and drives a task | **C** | runs on our Cloudflare Worker; the phone sends task + screen + last steps |
| `live/agent.py` realtime loop | hears, sees, acts in one loop | **B** | rebuilt in Swift around the runner; the loop is the app's job on iOS |
| `audio/` capture + VAD + STT | hears the user | **B** | `AVAudioEngine` + `SFSpeechRecognizer`; on-device where iOS allows, hosted only if the user picks it |
| `audio/` TTS | answers out loud | **B** | `AVSpeechSynthesizer`, `ar-EG` / `en-US` |
| `capture/` screen grab | sees the screen | **B** | `XCUIScreen` inside the runner; the app itself cannot see other apps |
| Windows UIA input | clicks and types in other apps | **B** | rebuilt in the runner over XCUITest; points are sent in SE space (375×667) and scaled there |
| `commands.py` line commands | act / find / check / say / task / draw | **B** | parsed in Swift; same verbs so the model prompt stays familiar |
| safety gate | refuses unsafe steps | **B** | consent per capability, destructive steps confirmed, secure fields refused |
| `tasks` | queued work with state | **B** | SwiftData `Task` + `Step`, survives restarts and offline |
| `app_notes.py` | per-app instructions | **B** | SwiftData `Memory(kind: .appNote)` |
| `providers/` (OpenAI, Gemini, OpenRouter, local) | model access | **C** | the Worker speaks OpenAI-compatible and holds the key; the app never does |
| `mcp` server | exposes tools to other agents | **D** | no inbound servers on iOS; replaced by App Intents and Shortcuts |
| `server/` (brain HTTP API) | the app↔brain wire | **C** | same idea, Worker-side |
| `orb.py` floating icon | always-visible icon | **D** | no floating windows on iOS; replaced by the app itself, the Live Activity and notifications |
| `system_actions.py` (lock, restart, shutdown) | machine control | **D** | not permitted; closest is Shortcuts actions the user approves |
| `autoupdate.py` | updates itself | **D** | App Store rules forbid self-updating; updates come by re-signing the new build |
| `win_audio` / WASAPI | device audio | **B** | `AVAudioSession` |
| updater releases | distribution | **D** | no side-loading store inside the app; installation is SideStore + a free Apple ID |

## What the phone can and cannot do

Allowed, with the user's consent: contacts, calendar, photos, files, clipboard,
notifications, Shortcuts and App Intents, speech, camera, location, local network,
and the app's own screen.

Allowed only through the runner (developer-mode, sideloaded, refreshed weekly):
reading other apps' accessibility trees, synthesising taps and typing, taking
screenshots of other apps.

Not allowed at all: running shell commands, reading other apps' data directly,
staying in the background indefinitely, floating over other apps, silent installs,
or bypassing any Apple security mechanism.

## Local-first

On the device from the first launch: conversations, tasks and their steps, memory
entries, notes, settings. Screenshots are stored only as evidence for a step, at
750 px JPEG 0.6, at most 50 per task and 200 in total, pruned oldest-first.

Two network calls leave the phone: the model call to our Worker, and the runner
call on 127.0.0.1. Nothing else.

Offline the app still opens, shows saved conversations, tasks, memory and notes,
and queues new steps. The model itself needs the network and the app says so in
plain words instead of showing a dead screen.
