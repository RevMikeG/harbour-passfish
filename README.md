# Passfish 0.2.0 — private development preview

Unofficial native Sailfish OS client for Proton Pass. Not affiliated with Proton.
This project does not bundle Proton software or use Proton's artwork. The
separately downloaded official Pass CLI remains under its own GPL-3.0-or-later
license. The prototype application source is GPL-3.0-or-later.

## Scope
Read-only vault and item lists, per-vault search, login metadata, explicit
password reveal for 15 seconds, manual session lock. It deliberately uses the
already authenticated test session in ~/protonpass-test from the CLI tests.
Authentication, unlock and logout remain terminal operations until secure
interactive process handling is implemented. No automatic password insertion,
editing, clipboard, persistent plaintext cache, or keyboard modification.

This is a development build, not a security-audited password manager. Inactive
app clears the displayed data and abandons pending requests. Qt and CLI memory
cannot be guaranteed zeroised. The CLI decrypts full item responses in process
memory. Sailjail is disabled for this prototype so it can reach the existing
test session; production requires a reviewed sandbox / restricted local broker.
Do not distribute publicly or use in production.

## Build
Use the Sailfish SDK target matching your phone (aarch64). From the source root:
    sfdk build

The RPM location depends on SDK configuration. Install on the Jolla only
after confirming the RPM and developer mode. CLI path:
    ~/protonpass-test/bin/pass-cli
Session directory:
    ~/protonpass-test/session
If locked, unlock in a terminal using the same session environment from the
CLI test; refresh in the app. No credentials go in a source repository.

## Test
1. Launch, press Refresh, verify vault list.
2. Select the development vault; search SFOS Test Login.
3. Open login, verify metadata, then reveal dummy password.
4. Verify it disappears after 15 seconds and upon leaving the app/detail.
5. Use Lock session from the vault page. Refresh must fail without exposing data.
6. Unlock from terminal and refresh. No real login changes or aliases created.

The JSON shape was verified against CLI 2.8.2 on the user's device. The source
has not been built with Sailfish SDK in the authoring environment.

## Private GitHub repository
Only create/push once the user chooses to do so. Use:
    gh repo create RevMikeG/harbour-passfish --private --source=. --remote=origin --push
Never push session files, test vault exports, or credentials. Verify visibility
with gh repo view --json visibility before making further pushes.
