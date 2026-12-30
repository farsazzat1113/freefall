# Installing FreeFall on the iPhone (iPhone SE, iOS 27, no computer)

FreeFall is not on the App Store and never will be. It is signed with your own
free Apple account on the phone itself, and the signature lasts seven days.

## What you need on the phone

- iOS 27, Developer Mode on (Settings → Privacy & Security → Developer Mode).
- Wi-Fi.
- Your free Apple account. A paid developer account is not needed and stops the
  installer, which is why the app must be signed with a free one.

## One-time setup: get SideStore onto the phone, with no computer

1. Install **a-Shell mini** and **WireGuard** from the App Store (both free).
2. In WireGuard, add the Loopback profile from `sideinstaller.net/loopback`
   (tap +, "Create from file or archive").
3. Turn Loopback on, open a-Shell mini, and run:

   ```sh
   curl -fsSL https://raw.githubusercontent.com/FrizzleM/siboot/main/ashell/install.sh | sh
   ```

4. When a-Shell asks for local network access, allow it. Pick **SideInstaller**
   on the Install tab and tap Install.
5. Tap **Start pairing**. iOS pairs the phone with itself: Settings → Privacy &
   Security → Developer Mode → **Pair with siboot**, then your passcode and the
   six-digit code.
6. Enter your Apple account on the signing page inside SideInstaller. The
   account and password are typed there only, never in a chat.
7. When it finishes, trust the developer: Settings → General → VPN & Device
   Management → your Apple ID → Trust.

If "Developer Mode" is missing from Settings, SideInstaller offers
`setup.sh reveal`: it installs a small profile that only reports the device
identifier, and the switch appears.

Fallback, if the on-device route is refused by Apple on the day: one five-minute
visit with a Windows PC, install AltServer, connect the phone once, install
SideStore from it. After that the phone never needs the PC again.

## Install FreeFall

1. On the phone, open the release page for the two files:
   `https://github.com/farsazzat1113/freefall/releases/tag/ios-latest`
   (`FreeFall.ipa`, and later `FreeFallRunner.ipa`).
2. Open SideStore → **+** → pick the downloaded `.ipa` → sign with your Apple ID.
3. Three sideloaded apps maximum with a free account: SideStore, FreeFall, and
   the runner. That is exactly three.

## The seven-day refresh

A free Apple account's signature expires after seven days. SideStore re-signs
the apps on the phone: open SideStore, tap **Refresh All**, keep it open until it
finishes. Do it every few days; a good habit is every Sunday and every Wednesday.
The runner must be opened once after each refresh, because iOS kills it when it
is re-signed.

If Apple answers with **error 7460**, the account's certificate slots are full.
Revoking an old certificate frees one, but any app signed with it stops working
until it is signed again, so only do it when SideStore says it is needed.

## What happens when it breaks

- **App will not open, "Untrusted Developer"**: Settings → General → VPN &
  Device Management → Trust.
- **App opens but the runner is not reachable**: open FreeFallRunner once, then
  return to FreeFall. The app polls `/status` every two seconds and says so on
  screen instead of hanging.
- **Nothing works after an iOS update**: pairing is invalidated; run the
  SideInstaller pairing step again and re-sign both apps.
