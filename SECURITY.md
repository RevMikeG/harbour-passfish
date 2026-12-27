# Security and release readiness

Passfish is an unofficial private development preview. It has not received an
independent security review. Keep access to an official Proton Pass client and
account recovery methods. Do not make Passfish your only password access method.

## Implemented safeguards

- Official CLI 2.8.2 aarch64 is pinned to a published SHA-256 digest. The installer
  uses certificate-validated HTTPS, refuses redirects, limits file size, and
  verifies a private temporary file before renaming it. No remote install scripts,
  unattended updates, or plaintext key fallback. Existing matching binaries are
  accepted. Executable ownership, mode and identity are checked; the verification
  cache is invalidated when file metadata changes.
- Backend runs as a normal user in a dedicated kernel session keyring. IPC is
  restricted and its local gate closes on lock and backend restart; it must
  authenticate again. Optional storage of the exact scoped CLI key uses native
  encrypted Sailfish Secrets with a separate custom passphrase. Restoring the key
  alone does not unlock the Proton session. Disabling persistence invalidates its
  marker even if collection cleanup fails.
- The standard package excludes disposable native Secrets probe code and its
  enabling marker. Real recovery controls are retained. Keyboard access is
  explicit and checks the expected process identity; selection is confirmed.

## Remaining risks and release blockers

- The desktop file disables Sailjail; the systemd user backend, globally installed
  Maliit integration, DBus service and downloaded executable need a packaging and
  sandbox review before claiming compatibility with Sailfish Harbour. Run the
  SDK validator and resolve its findings. Do not weaken system-wide security
  policies to get a validator pass.
- The same OS user, privileged processes or a compromised OS may interfere with
  the application, CLI, keyboard, clipboard or Secrets. Path-based verification
  before execution is not a defence against concurrent malicious same-user file
  replacement. A digest received via the official HTTPS manifest is not a separate
  signature verification scheme.
- The optional native backup needs independent review of collection ownership,
  authentication, cancellation, backup replacement, orphan cleanup, login/logout
  invalidation, and restart recovery. A user must protect both passphrases.
- Keyboard context and website hints are not a trusted binding to a verified
  browser origin. Users must check the active destination before inserting a
  credential. Clipboard clearing is best effort; other software may capture it.
- Existing login metadata edits pass title/email/username through CLI arguments;
  never put secret data there. New login secrets are supplied through stdin.
- The tested CLI version must be reviewed promptly when upstream fixes appear.
  A new pin should be tested against CLI schemas, authentication and key storage
  behavior; this build does not auto-update or claim support for later releases.
- Host-side unit tests are not a full security audit, SDK build, device test or
  proof of safe operation on every Sailfish device.

Report concerns privately to the maintainer without including vault contents,
session keys, access tokens, passwords, TOTP seeds or authentication URLs.
