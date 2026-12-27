# Passfish 0.9.0 — private development preview

Unofficial native Sailfish OS client for Proton Pass using separately installed official Pass CLI.
Not affiliated with Proton. GPL-3.0-or-later.

## Development scope

Native read-only vault and item lists, per-vault search, login metadata, explicit password reveal
for 15 seconds, manual session lock. 0.2.1 moves requests into a dedicated user service with its
own anonymous kernel session keyring. This avoids the unsupported persistent kernel keyring and
does not depend on the launcher and terminal sharing a keyring. The service's session data is
separate from the earlier CLI test session and remains encrypted by the official CLI.

The app accepts the verified existing CLI at ~/protonpass-test/bin/pass-cli or installs
a pinned official aarch64 CLI into ~/.local/share/harbour-passfish/cli/pass-cli.
The service session is at
~/.local/share/harbour-passfish/service-session. It is intentionally NOT copied or migrated from
the old session. Sign in to the backend once after starting it. A backend restart or device reboot
may require reauthentication unless the optional encrypted native backup is configured;
no plaintext filesystem-key fallback is used.

## Build and setup

Build from source using the Sailfish SDK aarch64 target:
    sfdk build

Install the resulting RPM on the Jolla. As the normal (non-root) user:
    systemctl --user daemon-reload
    systemctl --user enable --now passfish-backend.service
    systemctl --user status passfish-backend.service --no-pager

Launch Passfish and tap Install Proton Pass CLI if offered. The installation is explicit,
and an exact verified 2.8.2 legacy executable is accepted without downloading it again.
Choose Sign in, or use the terminal recovery command:

    harbour-passfish --service-login

Complete the official browser sign-in (do not share the URL). If required, type the extra
password only into the official interactive prompt. The CLI runs in the service's own PTY.
The graphical app has Sign in and Sign out in the pulley menu, Unlock session in the page header, and Set session lock in Settings. Browser sign-in preserves the active authentication connection while Passfish is in the background. The terminal commands remain available for recovery. Then configure a session lock if none exists:
    harbour-passfish --service-create-lock

Setting a code is a one-time operation for the current session. Use Lock session to
activate the existing lock; use Unlock session to verify the existing code. Version 0.2.3
also closes a memory-only backend access gate on manual lock, failed authentication,
backend restart, or five minutes without successful data requests. Unlock explicitly
activates Proton's server lock before asking for the code; a CLI success without a
code challenge cannot open the gate. No additional code is stored by Passfish.
If no code is configured, set one or sign out and sign in again. Login only opens the
gate following an observed official web sign-in challenge and successful CLI exit.

Unlock and logout through the same service:
    harbour-passfish --service-unlock
    harbour-passfish --service-logout

Launch Passfish normally from the app launcher and Refresh. Quit and relaunch; it should
still work without the terminal open. A terminal session may be closed after sign-in.
For testing, keep the service enabled and started; the RPM does not enable the user service on installation.

## Login management (0.3.0)

From a vault's pulley menu choose New login. Enter a title, username, email, password
and optional website. New credentials are passed as a JSON template on stdin, never
as command arguments or a temporary template file. On a login detail page, Edit login
changes title, username and email only; those metadata values are passed as CLI
arguments and may be visible to other processes, so do not enter secrets there.
The official CLI 2.8.2 does not provide a documented stdin input for in-place field
updates. Password, website, notes and other secret edits are deliberately disabled
rather than expose them or replace the item and lose its history. Remove entries
using Move to trash (with a remorse countdown). No permanent deletion is implemented;
restore from trash using another Proton Pass client. All writes require the unlocked
backend gate, and edit/trash verify the target is an active login. After a timeout or
uncertain write outcome, refresh before attempting the operation again.

## Search (0.5.1)

The item search field uses a native full-page list header and pulley layout.
A persistent ListModel updates only affected rows instead of replacing the model.
Filtering remains debounced by 250 milliseconds to avoid interrupting continuous typing. The filter is local and case-insensitive; it searches
item titles and types only. Search text is cleared when the vault is cleared or
the application goes into the background.

## Generator, authentication codes, secure notes and clipboard (0.4.0)

In New login use the official CLI generator to fill the password field. Choose 16–64
random characters or 4–10 passphrase words, with configurable numbers, uppercase and
(random passwords only) symbols. The generator output is kept in the active form; it
is not copied to the clipboard automatically. Forms are cleared when leaving the page,
on backgrounding, or when the vault data is cleared.

Login detail pages with a primary TOTP URI can show and copy the current code.
The backend computes RFC 6238 TOTP using Python's standard cryptographic library;
the URI/seed never crosses IPC. SHA1, SHA256 and SHA512, six/eight digits and supported
periods from 15–300 seconds are recognised. Live refresh does not reset the local idle
lock. Custom/extra-field TOTP codes and TOTP enrolment are not yet supported.

Choose New secure note in a vault. The note is created using a JSON template over
stdin. Existing supported note items show only their title until revealed; the note
is hidden after 30 seconds or as soon as the app is backgrounded. Editing existing
notes is deliberately not supported because CLI updates take plaintext arguments.

Copy username, email, password or TOTP using its dedicated button. The app attempts
to clear its own clipboard content after 30 seconds (or the code expiry, if earlier)
and on explicit lock, authentication, idle lock or clean app exit. It does not clear
a different value copied by the user. Copying persists when switching apps to allow
pasting; background suspension, abrupt process termination and clipboard history or
other applications may prevent clearing or retain copies. This is a convenience,
not a guaranteed deletion or secure autofill mechanism.

## Email aliases (0.5.0)

Choose New email alias in a vault's pulley menu. Passfish uses Proton Pass CLI's
alias create operation with a user-entered prefix (1–32 lowercase letters, digits
and interior hyphens). The CLI chooses its first available domain suffix and
forwarding mailbox; Passfish does not claim to select or change these. The prefix
is a command-line argument and becomes part of the public email address, so do not
include a secret. Alias creation is an immediate server-side action: cancelling
or failing to save a separate login does not delete the alias.

Copy the new alias or use it directly in a new login. An existing alias item
also has Copy alias and Use in new login actions. In New login, use Create an
email alias to create and fill the email field without losing the current draft.
Return to the list or select Done to refresh after a standalone alias creation.
Use Show aliases only to filter a vault. Addresses are read from the authoritative
alias_email field of a full item view, never guessed from the title.

This uses the existing Proton session. No SimpleLogin API key is stored or needed.
Forwarding-mailbox management, custom domain selection, enable/disable, deletion
and reverse alias operations remain in the official client. The Open SimpleLogin
button opens its standard HTTPS dashboard, without passing session data. If
desired, existing SimpleLogin aliases can be synced in Proton Pass's web settings
under Aliases; Proton states that enabling this sync cannot be undone. Passfish
does not enable it or change account settings.

After a failed or uncertain alias creation, unlock and check the vault before
retrying. Never automatically retry a creation request.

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
Production sandboxing and security review remain future work. Graphical login uses the official CLI's PTY; only a validated Proton account URL and known prompts are exposed. Unknown prompt text is never displayed; use the terminal command if the graphical flow cannot interpret a prompt. Only test with disposable login entries for now.

## Test

    python3 tests/test_backend.py

Tests check IPC operation allowlisting, response minimisation and native authentication event parsing against synthetic fixtures.
Device tests must verify build/install, backend startup, browser login, vault access from launcher,
relaunch without an open terminal, dummy password reveal/timeout, and session locking.

For 0.3.0 device testing, use a disposable entry: create, reveal, rename, verify password unchanged, trash, and confirm it can be restored in another Proton Pass client.

For 0.4.0 device testing, use a disposable login and note: generate a random password and passphrase; create and reveal the note; verify a primary TOTP code against another client at rollover; verify clipboard paste, clearing and preservation of unrelated replacement text; verify session lock.

For 0.5.0 device testing: open an existing alias, copy it, start a login from it, create a disposable alias directly, create one from a new login draft, confirm the aliases in the official client, and verify forwarding using a harmless test email.


## Keyboard: Passfish keyboard (private development preview)

The keyboard is a separate, manually selected Sailfish Maliit layout, inspired by
[keepass-kbd](https://github.com/solboki/keepass-kbd). No stock keyboard files are replaced.
Install the RPM, restart the user backend and Maliit, and enable Passfish in
Settings > Text input > Keyboards, alongside your usual keyboard.

In Passfish, configure a Proton session lock if you have not already done so,
unlock and load your vaults, then select **Enable keyboard access** from the
Vaults pulley menu. This activates the real Proton session lock and clears the
app's displayed data. In a disposable login form, switch to Passfish, enter
the existing session code using the mini keyboard, choose a vault and login
(search accepts login titles and vault names), then choose one field. Confirm the
destination and tap Insert; ABC returns to the normal keyboard.

- Inserts username, email, password, or the primary TOTP individually using
  Maliit's input method, without copying to the system clipboard or submitting a form.
- Passwords require a masked/sensitive destination as reported by the input method.
- Confirmation expires after ten seconds or TOTP rollover, whichever is earlier.
  Layout changes, keyboard deactivation and reported input changes clear pending values.
- Keyboard access defaults off and does not persist across backend restarts or login/logout.
  Disable it from the Vaults pulley. The existing five-minute inactivity gate applies.
- A D-Bus bridge checks the caller UID/PID and root-owned Maliit executable identity
  before forwarding only keyboard operations to the existing private backend socket.
  On Sailfish 5.2, the Qt5 booster is accepted only when its executable is root-owned,
  the caller command line identifies Maliit, and its executable mapping matches the
  root-owned installed /usr/bin/maliit-server device and inode. The generic booster
  and invoker are not blanket-authorised. This is not an unspoofable attestation of
  code execution: a malicious same-UID process remains outside the security model.
  A keyboard cannot enable its own access. This is defence in depth, not a security
  boundary against another compromised process or QML layout running as the same user.
- The mini keyboard supports printable ASCII lock codes/search. Other codes can be
  entered in the main app. There is no verified website/app matching; manually verify
  the destination. Android compatibility and device-specific Maliit paths need testing.
  Use only synthetic test entries until the complete flow and security are reviewed.

If the keyboard says the caller is not authorised, report the executable path
(not your session code): `pid=$(systemctl --user show -p MainPID --value maliit-server); readlink /proc/$pid/exe`.
Do not loosen the allowlist or socket permissions.

Device tests: verify layout selection, unlock with wrong and correct dummy codes,
search, insert each field, reject password into a non-sensitive input, cancel/expire
confirmation, switch keyboard, lock, disable access and restart the backend.

0.6.1 caller identity fixture test (Linux C++11):

    g++ -std=c++11 -Wall -Wextra tests/test_keyboardcaller.cpp -o /tmp/passfish-keyboard-test
    /tmp/passfish-keyboard-test


## 0.7.0 keyboard improvements

- **All logins** explicitly loads active login metadata one vault at a time (maximum
  40 vaults and 10,000 entries; Stop finishes the current vault). It does not
  fetch passwords, TOTP seeds or notes for search. Results show the vault name.
  This uses vaults visible to the CLI; it may include vaults hidden in other Proton clients.
- Search matches title and vault name, not stored URLs. A private Lipstick compositor
  API may supply the foreground application ID; a whole-title-token heuristic
  ranks possible native-app matches, clearly marked Suggested. Browsers and unknown
  apps do not receive app-based suggestions. This is not verified website or app
  matching; manually confirm the destination. No external context is sent to Proton.
- Up to 20 recently selected login references are kept only in the unlocked backend
  gate's memory; disabling keyboard access, lock, expiry or restart clears them.
  They reflect successful field retrieval, not a verified insertion.
- In 0.7.0 the picker returned to the previous keyboard by default. Since 0.9.0-3,
  it stays selected after insertion; tap ABC when you want to return.
- The final explicit insertion still checks opt-in, expiry and sensitive input
  status; if a foreground app ID was available, it must be unchanged at confirmation.
  A visible idle picker checks the lock every 15 seconds and clears its contents if
  locked, disabled or the status check fails. The app-ID check cannot verify a
  destination website or individual field; it does not replace human confirmation.
- No changes to Proton authentication or keyrings; full sign-in may still be needed
  after reboot. No new persistent credential storage.

Run `python3 tests/test_backend.py`, `node tests/test_keyboard_search.js` and the
caller identity fixture above. Device-test all-vault search (duplicate item titles
in two vaults), app suggestions, browser manual search, recently selected items,
manual return to ABC, expiry and blocked insertion after disable/lock.


## 0.7.1 website hints (Sailfish Browser)

The native browser's user-owned SQLite database can contain its saved active tab.
Passfish reads it in read-only mode, under the ordinary user, returning only
scheme, hostname and effective port. Paths, queries, cookies, forms and browsing
history are not returned. No privileged helper or browser modification is used.
Inspired by the read-only native path in
[HtheB/futo-keyboard-sailfish](https://github.com/HtheB/futo-keyboard-sailfish).

When the compositor identifies Sailfish Browser, the saved tab hint appears in
the login list. Select a vault or All logins, then **Check URLs**. This explicitly
compares the CLI's standard single URL field for up to 60 loaded, currently
filtered logins per batch (Stop ends after the current request). Exact URL origin
matches sort first; repeat to check more. The primary URL may be the only URL
returned by the CLI; alternative saved URLs are not guaranteed to be searched.
No password or note is fetched for URL checks. Unavailable or unrecognised
single-field output produces no match. The saved tab hint is rechecked before
inserting from a matching entry, and the existing explicit confirmation remains.

A saved tab is **not proof of the current website**, especially after a redirect,
private tab, background tab or delayed database update. Do not treat URL matches
as trusted autofill. Manual selection remains available even without a saved
site, and Android browser origin detection is not implemented. No URL index,
browser history or site-match state is persisted by Passfish.

Device test with synthetic entries: example.com and example.org, same title
in multiple vaults, HTTPS vs HTTP, different ports, and a lookalike host,
then verify match ranking, stop/resume, private browsing caveat, and explicit
field confirmation. The standard CLI URL-field output needs device validation.

## 0.7.2 launcher icon

Original fish/keyhole artwork on the circular 86×86 Sailfish icon silhouette,
inspired by the user-supplied Sailfish Apps icon templates (CC BY 3.0).
The circle's geometry follows the template; no Jolla or Proton logo is used.
The editable SVG master is in `icons/harbour-passfish.svg`. PNGs are rendered
at 86, 108, 128 and 172 pixels and installed in hicolor with the existing
`Icon=harbour-passfish` desktop entry. No backend or authentication changes.


## 0.7.3 native secure storage capability probe

This release deliberately does not migrate or change any Proton session or
encryption key. The device has Sailfish Secrets but does not advertise the
freedesktop Secret Service expected by the Proton CLI D-Bus provider.

To validate the native device-lock-backed storage independently using only
32 disposable random bytes (enable a device security code first), run as
the regular device user, not root:

    harbour-passfish --native-storage-probe-write
    harbour-passfish --native-storage-probe-read

Compare the printed SHA-256 fingerprints. Reboot, unlock the phone, and run
the read command again. It should report the same fingerprint. Finally:

    harbour-passfish --native-storage-probe-delete

The probe uses native standalone device-lock encryption with OwnerOnlyMode,
DeviceLockRelock, and system-mediated authentication; there is no file
fallback or actual Proton session access. Only the probe fingerprint is
printed, not the dummy bytes. Qt/Sailfish runtime verification is required.
Success does not establish resistance to all same-UID attacks or demonstrate
that the CLI itself can restore its session; that is a separate next step.

### 0.7.3-3 encrypted collection probe

On a device where the original standalone probe returns authentication error 11
after reboot, compare a separate owner-only collection using the default native
encrypted-storage plugin. It retains the DeviceLockRelock policy and uses no
plaintext fallback. Its name and dummy value are independent of the original
probe; the original commands remain available for comparison and cleanup.

    harbour-passfish --native-collection-probe-write
    harbour-passfish --native-collection-probe-read

Compare the SHA-256 fingerprints, reboot and unlock the device, then run only:

    harbour-passfish --native-collection-probe-read

Do not run write again until the test has completed. If creation or storage
fails, a partial test collection may remain; the explicit cleanup command
removes only that fixed disposable collection:

    harbour-passfish --native-collection-probe-delete

No actual Proton session or encryption key is migrated by this release.

0.7.3-4 corrects the test collection name to `PassfishNativeProbeV2` (SQLCipher
accepts at most 31 ASCII alphanumeric characters) and prints the native error
message for disposable probe operations. The earlier rejected name did not
identify a valid collection. Probe commands and encryption policy are unchanged.

### 0.7.3-5 stable probe process identity

Some Sailfish Secrets daemon versions may identify applications by their full
command line if executable and booster cgroup detection fail. Keep the command
line the same for every operation, providing a dummy operation selector through
stdin (not a password). The new collections have separate valid fixed names.

    printf 'device-write\n' | /usr/bin/harbour-passfish --native-collection-probe
    printf 'device-read\n' | /usr/bin/harbour-passfish --native-collection-probe

After reboot/unlock, repeat only the read. If device-lock authentication still
fails, separately test custom lock with relock on each access:

    printf 'custom-write\n' | /usr/bin/harbour-passfish --native-collection-probe
    printf 'custom-read\n' | /usr/bin/harbour-passfish --native-collection-probe

Choose a disposable test passphrase through Sailfish's system prompt, not stdin.
Repeat the read after reboot. Explicit cleanup uses the same command line:

    printf 'device-delete\n' | /usr/bin/harbour-passfish --native-collection-probe
    printf 'custom-delete\n' | /usr/bin/harbour-passfish --native-collection-probe

Both collections use OwnerOnlyMode and the native encrypted storage plugin.
Neither changes the original probes or any Proton session data. A successful
test establishes storage persistence only for that invocation context;
production application identity and authentication still need validation.

## 0.8.0-1 backend-context persistence test

The custom-lock collection probe passed in a regular terminal, including after
reboot. This release validates a distinct disposable collection from the
actual systemd user backend context, with a stable helper invocation. It also
counts matching Proton keyring metadata entries in /proc/keys (never reads or
prints actual key bytes or arbitrary descriptions).

    systemctl --user daemon-reload
    systemctl --user restart passfish-backend.service
    harbour-passfish --service-storage-probe-write
    harbour-passfish --service-storage-probe-read

Choose a disposable custom passphrase via the Sailfish prompt. Reboot and
unlock the phone, ensure the backend is active, and repeat only the read.
After an ordinary Proton sign-in through Passfish, run:

    harbour-passfish --service-keyring-check

Cleanup of only the new dummy collection:

    harbour-passfish --service-storage-probe-delete

No real key migration, storage or recovery has been implemented. The CLI
provider remains kernel keyring; a backend restart can still require login.

## 0.8.0-2 opt-in native key persistence

Experimental: back up only the exact session-scoped Proton CLI kernel key,
directly linked in the backend's private keyring, into an owner-only native
encrypted collection with custom-passphrase authentication on every access.
Supported key labels are the current and previous scoped naming formats;
legacy unscoped keys and unsupported payloads fail closed. No key data or
fingerprint is printed, sent over the backend request socket or put in files,
arguments or the environment. A non-secret random marker in the private CLI
session directory binds restoration to this backup; sign-in and sign-out
invalidate it. The native collection must be explicitly forgotten before any
new backup. Qt/native Secrets and kernel transient memory are not a defence
against a fully compromised OS or all same-user attacks.

After installing, restart the backend and sign in normally if necessary.
Set a Proton session lock if needed and unlock Passfish, then:

    harbour-passfish --service-keyring-check
    harbour-passfish --service-native-key-backup

Choose a strong separate custom passphrase through the native prompt. After
reboot, unlock the device, ensure the backend is active, and BEFORE any
Proton sign-in, refresh or unlock operation run:

    harbour-passfish --service-native-key-restore
    harbour-passfish --service-unlock

Restoration never opens Passfish's authentication gate; the existing Proton
session code remains required. If restoration fails, do not keep retrying
or use other key providers. Normal login remains the recovery option.
Forget the backup (disables the marker before deletion):

    harbour-passfish --service-native-key-forget

No automatic restoration or plaintext fallback is implemented.

0.8.0-3 corrects the Proton session directory: the configured parent is
`service-session`, and CLI data and the session-specific keyring name
are based on its private `.session` subdirectory. Both directory layers
are checked; the non-secret restore marker remains in the parent, where
login/logout invalidation already operates. No credential format or
authentication policy is changed.

0.8.0-4 adds the scoped key label confirmed on the test device for
Proton CLI 2.8.2: `keyring:cli-local-key:<sha256(canonical .session)>@ProtonPassCLI`.
Backup still requires exactly one matching directly linked key; restore
refuses to overwrite any supported scoped label. Existing record indices
are retained.

0.8.0-5 moves the random non-secret restore marker to a dedicated Passfish
`native-state` directory alongside the CLI directory, with file and directory
fsync. It blocks normal login while a restore marker exists, and blocks
unlock/create-lock until the native key is restored after backend restart.
Logout invalidates both marker locations. Explicit forget disables both
markers and removes the encrypted collection. The previous missing marker is
not reconstructed. Forget the orphan backup and sign in again before making
a new backup. Before and after reboot use:

    harbour-passfish --service-native-key-status

Expected after backup: marker present, kernel ready yes. After reboot:
marker present, kernel ready no; restore explicitly first.

## 0.8.1-1 graphical native session persistence

Settings: enable Remember session only after unlocking Passfish. The system
Sailfish Secrets prompt handles the storage passphrase. On startup, Passfish
queries only boolean session status; when a remembered key needs restoring,
Restore saved session runs native restoration and then the normal verified
Proton session lock challenge. Restoring the encryption key alone never opens
the gate. Native dialogs handle their own cancellation; no passphrase is
relayed through QML. Existing terminal recovery commands remain.

Graphical sign-out restores the key first if necessary and removes the saved
native collection before running official logout; if the native step fails
the logout is not attempted. Forget removes the marker first even if native
collection deletion fails; a leftover encrypted collection can be removed
from Settings > Remove previous backup. Terminal sign-out also restores and forgets a saved backup before official
logout. Explicitly forget a leftover backup if a previous removal failed.

The Settings page also contains session-lock configuration and the
per-backend keyboard access control. In this historical 0.8.1 build, Vaults had up to five pulley items; 0.9.0 reduces this to four.

Device test: install and restart the backend, launch Passfish, select Restore
saved session, enter the native storage passphrase and then the Proton session
lock code. Verify vault access. Test cancelling each security prompt, locking
and unlocking again (no native prompt while already restored), Settings
forget and re-enable, reboot and restore, keyboard opt-in, and sign-out
removes the backup. No changes to the native helper format or collection name.


## 0.9.0-1 private release candidate

- At most four items in each pull-down/push-up menu, checked by a regression test.
  Unlock/restore remains in the Vaults header; the alias-only filter is below item search.
- About is available from Settings, with version, licence and official CLI documentation.
- If the backend finds no verified CLI, the app offers an explicit install.
  The managed executable is pinned to official Proton CLI 2.8.2 for aarch64,
  including its SHA-256 digest as published by Proton. HTTPS certificate validation
  is enabled, redirects are refused, and a private temporary file is verified
  before an atomic replacement. The download is not an install script.
  The existing test location is accepted only if the identical executable verifies.
  Do not replace it with an arbitrary newer release: updating the pin requires
  compatibility and security review. There is no unattended update.
- The real encrypted native session backup and restoration implementation is unchanged.
  The default build excludes the experimental native storage probes and disables
  their backend diagnostic entry points. Historical probe instructions above are
  for development builds only; build with qmake CONFIG+=passfish_development_probes
  to include them. Keep the real terminal recovery commands.
- See SECURITY.md for outstanding security and packaging concerns. This is a
  private candidate, not an audited or Harbour-approved public release.

Run the Python regression tests with:
    python3 -m unittest discover -s tests -p 'test_*.py'

Run the keyboard search fixtures with:
    node tests/test_keyboard_search.js

After the SDK build, validate the RPM with sfdk check and review any findings.
On the Jolla, verify existing login, a native restore after reboot, session lock,
alias filtering and keyboard confirmation. Test fresh CLI installation only on
a disposable test setup; do not delete a working account or session to test it.

## 0.9.0-3 keyboard insertion

Keep the Passfish layout selected after inserting any field. The selected login
remains available while the picker is active; tap ABC to return to the previous
keyboard manually. This supports multi-page sign-ins. If the keyboard is hidden
or deactivated, the picker still clears its state and pending values for security;
select the login again if necessary. Each field still requires its own confirmation.
