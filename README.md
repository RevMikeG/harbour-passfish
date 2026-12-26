# Passfish 0.2.2 — private development preview

Unofficial native Sailfish OS client for Proton Pass using separately installed official Pass CLI.
Not affiliated with Proton. GPL-3.0-or-later.

## Development scope

Native read-only vault and item lists, per-vault search, login metadata, explicit password reveal
for 15 seconds, manual session lock. 0.2.1 moves requests into a dedicated user service with its
own anonymous kernel session keyring. This avoids the unsupported persistent kernel keyring and
does not depend on the launcher and terminal sharing a keyring. The service's session data is
separate from the earlier CLI test session and remains encrypted by the official CLI.

The development CLI path is still ~/protonpass-test/bin/pass-cli. The new session is at
~/.local/share/harbour-passfish/service-session. It is intentionally NOT copied or migrated from
the old session. Sign in to the backend once after starting it. A backend restart or device reboot
may require reauthentication; no filesystem-key fallback is used.

## Build and setup

Build from source using the Sailfish SDK aarch64 target:
    sfdk build

Install the resulting RPM on the Jolla. As the normal (non-root) user:
    systemctl --user daemon-reload
    systemctl --user start passfish-backend.service
    systemctl --user status passfish-backend.service --no-pager
    harbour-passfish --service-login

Complete the official browser sign-in (do not share the URL). If required, type the extra
password only into the official interactive prompt. The CLI runs in the service's own PTY.
The graphical app also has Sign in, Unlock session, Set session lock and Sign out in the pulley menu. Browser sign-in preserves the active authentication connection while Passfish is in the background. The terminal commands remain available for recovery. Then, optionally:
    harbour-passfish --service-create-lock

Unlock and logout through the same service:
    harbour-passfish --service-unlock
    harbour-passfish --service-logout

Launch Passfish normally from the app launcher and Refresh. Quit and relaunch; it should
still work without the terminal open. A terminal session may be closed after sign-in.
For testing, keep the service started; it does not auto-start on installation.

## Security boundaries and remaining work

The service only listens on a local Unix socket in a mode-0700 user runtime directory with a
mode-0600 socket. It checks Linux peer credentials and requires the installed root-owned
/usr/bin/harbour-passfish executable. Requests are limited to named operations with structured
identifiers. It does not execute arbitrary commands. Metadata responses omit passwords,
TOTP seeds, notes and other unnecessary content. It forwards only the selected password on
explicit reveal. Interactive auth output is routed to the authorised terminal, not logged.
No vault data is persistently cached in app-owned plaintext files.

This is NOT a security-audited password manager. Same-user executable checks are defence in
depth, not a complete boundary against compromised processes of the same UID. The development
CLI binary is user-installed. Sailjail remains disabled for this preview; Qt and the CLI's
process memory cannot be guaranteed zeroised. No credentials or session files belong in Git.
Automatic backend start, production sandboxing, secure persistent storage, and keyboard
integration are future work. Graphical login uses the official CLI's PTY; only a validated Proton account URL and known prompts are exposed. Unknown prompt text is never displayed; use the terminal command if the graphical flow cannot interpret a prompt. Only test with disposable login entries for now.

## Test

    python3 tests/test_backend.py

Tests check IPC operation allowlisting, response minimisation and native authentication event parsing against synthetic fixtures.
Device tests must verify build/install, backend startup, browser login, vault access from launcher,
relaunch without an open terminal, dummy password reveal/timeout, and session locking.
