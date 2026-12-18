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
| `.github/workflows/our-build.yml` | Builds the three installable files on GitHub's public runners and keeps each one as a downloadable artifact: the macOS DMG (`scripts/build_dmg.sh`), the Windows MSI (`clients/windows/packaging/build-msi.ps1`), the Linux AppImage (`clients/linux/packaging/build-appimage.sh`). |
| `OUR-BUILD.md` | This file: where the code comes from and every change we make to it. |

Nothing else in the tree was changed to make the build work: the build scripts,
the pinned toolchains and the pinned dependencies are upstream's.

## Changes to upstream code

None yet. Every change we make from here is listed in this section, with the
file, what it does and why, so the diff against upstream stays readable.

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
