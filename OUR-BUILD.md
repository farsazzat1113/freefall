# OUR-BUILD: our own build of Freefall

This repository is a copy of [Freefall](https://github.com/walidboulanouar/freefall),
made so we can build the tool ourselves and review and fix its bugs on our own
copy. It is a copy, not a rewrite, and it stays honest about where it came from.

## Provenance

- Upstream: https://github.com/walidboulanouar/freefall
- Forked from `main` at commit `2a563a4d4ed8cb9bc462d7e97de3753e4363d534`
  (upstream `main` on 2026-12-18).
- Licence: MIT. The upstream `LICENSE` file is unchanged, including its
  copyright line ("Copyright (c) 2026 Freefall contributors"). Nothing in this
  fork removes or replaces the upstream copyright notice or attribution.
- The upstream README, documentation, scripts and tests are kept as they are
  unless this file says otherwise.

## What we added

| File | What it does |
| --- | --- |
| `.github/workflows/our-build.yml` | Builds the installable files on GitHub's public runners and keeps each one as a downloadable artifact: the Windows MSI (`clients/windows/packaging/build-msi.ps1`) and the Linux AppImage (`clients/linux/packaging/build-appimage.sh`). The Mac app (`scripts/build_dmg.sh`) is paused for now and kept commented out in the same file: Windows is the machine we build for. The Windows job also runs upstream's own checks after building - `scripts/ci/check_msi.py tables` and `clients/windows/packaging/check-msi.ps1` - which install the MSI on the runner, check the Start menu entry, PATH and the installed brain, then remove it. |
| `OUR-BUILD.md` | This file: where the code comes from and every change we make to it. |

Nothing else in the tree was changed to make the build work: the build scripts,
the pinned toolchains and the pinned dependencies are upstream's.

## Changes to upstream code

None yet. Every change we make from here is listed in this section, with the
file, what it does and why, so the diff against upstream stays readable.

## History of this fork

- 2026-12-18: forked from upstream `main`. Added `OUR-BUILD.md` and
  `.github/workflows/our-build.yml`. First build: Windows MSI (29.1 MB) and
  Linux AppImage (73.5 MB) both built from upstream's scripts, unmodified, on
  the free public runners. Upstream's CI and CodeQL/Scorecard workflows were
  left enabled by GitHub on the fork; the CI runs were cancelled because GitHub
  serialises runs here and they were holding the queue.
- 2026-12-18: macOS job paused (Windows first). Added the MSI install check to
  the Windows job so a build only counts as good when the package actually
  installs.

## How to run the build

1. Open the Actions tab, pick **our-build**, press **Run workflow** (it also runs
   on every push to `main`).
2. Each job uploads its file to the run page under **Artifacts**:
   `freefall-macos-dmg`, `freefall-windows-msi`, `freefall-linux-appimage`.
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
