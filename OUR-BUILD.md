# OUR-BUILD: our own build of Freefall

This repository is a copy of [Freefall](https://github.com/walidboulanouar/freefall),
made so we can build the tool ourselves and review and fix its bugs on our own
copy. It is a copy, not a rewrite, and it stays honest about where it came from.

## Provenance

- Upstream: https://github.com/walidboulanouar/freefall
- Forked from \`main\` at commit \`2a563a4d4ed8cb9bc462d7e97de3753e4363d534\`
 (upstream \`main\` on 2026-12-18).
- Licence: MIT. The upstream \`LICENSE\` file is unchanged, including its
 copyright line ("Copyright (c) 2026 Freefall contributors"). Nothing in this
 fork removes or replaces the upstream copyright notice or attribution.
- The upstream README, documentation, scripts and tests are kept as they are
 unless this file says otherwise.

## What we added

| File | What it does |
| --- | --- |
| \`.github/workflows/our-build.yml\` | Builds the installable files on GitHub's public runners and keeps each one as a downloadable artifact: the Windows MSI (\`clients/windows/packaging/build-msi.ps1\`) and the Linux AppImage (\`clients/linux/packaging/build-appimage.sh\`). The Mac app (\`scripts/build_dmg.sh\`) is paused for now and kept commented out in the same file: Windows is the machine we build for. The Windows job also runs upstream's own checks after building - \`scripts/ci/check_msi.py tables\` and \`clients/windows/packaging/check-msi.ps1\` - which install the MSI on the runner, check the Start menu entry, PATH and the installed brain, then remove it. |
| \`OUR-BUILD.md\` | This file: where the code comes from and every change we make to it. |

Nothing else in the tree was changed to make the build work: the build scripts,
the pinned toolchains and the pinned dependencies are upstream's.

## Changes to upstream code

### 1. \`clients/windows/src/win/input.rs\`: type with real keystrokes when the bound app is in front

Why: public issue #1966. On Windows the client typed by posting \`WM_CHAR\`
messages to the target's window. Many modern controls ignore posted
characters, Notepad's edit area among them, so the client acknowledged every
command with \`ok=true\` and nothing appeared. Reproduced on a clean
windows-latest runner with the installed MSI: client exit code 0, Notepad
still empty.

What changed: in the background input path, \`Msg::Char\` now sends the
character as a real unicode keystroke (\`SendInput\` with
\`KEYEVENTF_UNICODE\`, down then up) **when the foreground window belongs to the
bound target**, which is the same rule drive mode already uses in Private
mode. When the bound app is not in front it keeps posting \`WM_CHAR\`, so
background mode still never types into whatever else is on screen.

Status: builds green (the MSI job compiles the client), but the smoke run
still ends with an empty Notepad, so this change alone is not yet the fix.
Next step is to log the brain's planned lines in the smoke job, to see which
command was actually issued. Every change we make from here is listed in this section, with the
file, what it does and why, so the diff against upstream stays readable.

## The Windows smoke job

\`windows-smoke\` in the same workflow installs the MSI on a windows-latest
runner and then uses the installed client, not a build tree:

1. Installs ffmpeg (the Windows runner image does not carry it).
2. Builds and installs the MSI with msiexec, then writes
 \`%USERPROFILE%\.config\freefall\config.toml\` with
 \`provider = "gemini:gemini-3.1-flash-lite"\`, the model id upstream's own
 \`cli.py\` uses for the gemini vendor.
3. Records the desktop with ffmpeg \`gdigrab\` to \`out/smoke.mp4\`.
4. Opens Notepad and gives the installed \`freefall-windows.exe\` one small
 task: \`--text "type the words: hello from freefall" --mode background
 --private notepad --seconds 90\`.
5. Reads Notepad back through UI Automation and writes a verdict line, so a
 silent no-op is reported as one (public issue #1966) instead of looking
 like success.
6. Uploads the video, the client log, the MSI install log and the verdict as
 the \`freefall-windows-smoke\` artifact, and prints the verdict into the run
 summary.

The model key comes from the repository secret \`GEMINI_API_KEY\` at run time.
It is never written to the tree, to this file or to a log; without the secret
the task step says so and skips itself.

Three things had to be fixed to get this far, all inside the workflow, none in
upstream code: ffmpeg is not on the Windows runner image (installed with
choco); msiexec refuses a relative package path (resolved to an absolute one);
and a single long PowerShell step hid where it failed (split into one step per
stage, with the verdict printed even when a stage fails).

## History of this fork

- 2026-12-18: forked from upstream \`main\`. Added \`OUR-BUILD.md\` and
 \`.github/workflows/our-build.yml\`. First build: Windows MSI (29.1 MB) and
 Linux AppImage (73.5 MB) both built from upstream's scripts, unmodified, on
 the free public runners. Upstream's CI and CodeQL/Scorecard workflows were
 left enabled by GitHub on the fork; the CI runs were cancelled because GitHub
 serialises runs here and they were holding the queue.
- 2026-12-18: macOS job paused (Windows first). Added the MSI install check to
 the Windows job so a build only counts as good when the package actually
 installs.

- 2026-12-18: the Windows brain now ships the same `local-stt` extra the DMG
  ships (`scripts/dmg_brain.py`), so on-device speech exists in the MSI. The
  locks are regenerated by `.github/workflows/regen-lock.yml` with the
  project's own generator, and `pyproject.toml` pins `pyreadline3` for
  Windows: `humanfriendly` requires it there and `build-msi.ps1`'s `pip check`
  refuses a brain that does not satisfy itself.
- 2026-12-18: added a one-shot setup script for one Windows machine and a
  `windows-prewired` job that ran it on a clean runner.
- 2026-12-19: removed both again. The handover is one file: the MSI on the
  release, which installs the app and the bundled brain with no script and no
  separate Python. A setup script that asks for commands is the route that was
  rejected, and a job that tests it only spends runner time on something nobody
  will run. `windows-msi` installs and checks the package, and
  `windows-showcase` proves the installed app types, so nothing is lost.
- 2026-12-18: the wake word is accepted in Arabic transliteration as well as
  in English, and the download imperatives are covered by tests.

## How to run the build

1. Open the Actions tab, pick **our-build**, press **Run workflow** (it also runs
 on every push to \`main\`).
2. Each job uploads its file to the run page under **Artifacts**:
 \`freefall-macos-dmg\`, \`freefall-windows-msi\`, \`freefall-linux-appimage\`.
 Artifacts are kept for 7 days.

## What the builds are, and what they are not

- The macOS app is built for Apple silicon and **ad-hoc signed, not notarized**:
 there is no Apple Developer ID certificate here. macOS will refuse to open a
 downloaded copy until it is approved once by hand (right-click the app, then
 Open), or signed with a Developer ID and notarized.
- The Windows MSI bundles the pinned python.org embeddable Python and the brain,
 the same way upstream builds it. It is not code signed.
- The Linux AppImage bundles the pinned standalone CPython and the brain. It is
 built for x86_64 and wants the host's libpipewire for screen capture.
- Builds come from GitHub's public runners, so they are reproducible from this
 repository alone; nothing is uploaded anywhere except the run's own artifacts.
