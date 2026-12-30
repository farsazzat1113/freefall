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
| GitHub Actions, macOS runner | Queued for over an hour across `macos-15`, `macos-14` and `macos-13`; Windows and Linux jobs on the same repository ran normally. GitHub status page showed all systems operational and billing showed the included-usage discount covering everything. No macOS machine was ever assigned. |
| Codemagic, free tier, public repository URL | Application added without any GitHub access; workflow `FreeFall iOS (unsigned ipa)` accepted and started. Build waits for a free Mac mini M2. |

The app build itself has not yet produced an `.ipa`, so there is nothing to install. That is the current blocker, and it is capacity, not code.

## 4. Simulator evidence

Pending: the simulator screenshot step runs after the device build in the same job, so it needs the same machine.
