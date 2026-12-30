# Test report

Everything below was run, not planned. Each line says where it ran and what came back.

## 1. Source and licence

- Upstream: `walidboulanouar/freefall`, MIT licence, v0.6.0. Read the licence file: the copyright line reads "2026 Freefall contributors".
- Our copy: `farsazzat1113/freefall`, public.

## 2. The brain (Cloudflare Worker)

- Deployed to the user's own Cloudflare account; Workers AI bound server side, so no key exists on the phone or in the repo.
- Live check: `POST https://freefall-phone.farsazzat13.workers.dev/api/ask` with `{"prompt":"hello"}` returned
  `{"reply":"Hello, how can I help you today.","model":"@cf/meta/llama-3.3-70b-instruct-fp8-fast"}`.
- Verdict: working, free tier, no card.

## 3. iOS build

| Route | Result |
| --- | --- |
| GitHub Actions, macOS runner | Queued for over an hour across `macos-15`, `macos-14` and `macos-13`; Windows and Linux jobs on the same repository ran normally. GitHub's status page showed all systems operational and billing showed the included-usage discount covering everything. No macOS machine was ever assigned. Runs left queued. |
| Codemagic, free tier, public repository URL | Working. Application added with no GitHub access at all (HTTPS clone of the public repository), workflow `FreeFall iOS (unsigned ipa)` ran on a free Mac mini M2 and finished in 2m 31s. |

### The artifact

- Build: https://codemagic.io/app/6b356bce1575958e53a7e2b4/build/6b356bef7c1243a5f231a009 (commit 96d9dfc, branch main).
- `FreeFall.ipa`, 128,316 bytes, SHA-256 `8b1fa60a196cdf03bec101955e1a4d92f8368a49345dc0e744a8b7fbf4d9f6d3`, identical to the checksum the build wrote itself.
- Contents: `Payload/FreeFall.app` with the `FreeFall` binary (569 KB, Mach-O 64-bit arm64), `Info.plist`, `PkgInfo`.
- `CFBundleIdentifier` com.farsazzat13.freefall, version 0.1.0 (1), `MinimumOSVersion` 17.0, iPhone only.
- No `_CodeSignature`: unsigned, so the phone signs it with the user's own free Apple ID.
- Free tier in use: 3 of 250 Mac mini M2 minutes this month, no card on file.

## 4. Simulator evidence

Still pending: the simulator screenshot step belongs to the GitHub workflow, which never got a machine. It is worth adding the same screenshot step to the Codemagic workflow so a picture of the running app comes out of every build.
