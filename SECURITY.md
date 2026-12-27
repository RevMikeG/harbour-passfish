# Security and privacy

Passfish is an unofficial Proton Pass client. It has not undergone an independent security audit. Keep access to an official Proton Pass client, your account recovery information and any recovery codes. Use Passfish at your own discretion.

## How Passfish handles your data

- **Official sign-in:** Proton account authentication takes place on Proton's website. Passfish uses the official, checksum-verified Proton Pass CLI 2.8.2 and a dedicated background service running as your normal Sailfish user.
- **Session protection:** The service uses its own Linux kernel session keyring. Access is restricted to the installed app and its authorised keyboard bridge. Access closes on manual lock, inactivity, authentication failure or backend restart.
- **Remembered sessions:** When you enable this option, the session encryption key is backed up in native Sailfish Secrets, protected by a separate custom storage passphrase. No plaintext key-file fallback is used. You must still unlock the Proton session. Forgetting a saved session disables restoration even if removing the old encrypted collection is interrupted.
- **Vault data:** Passfish does not maintain its own persistent plaintext vault cache. Credentials are retrieved for the requested actions. Passwords, notes and authentication codes are hidden after the relevant timeout or when leaving the view.
- **Keyboard:** Access is off by default and requires explicit enablement. Each credential is individually confirmed. Password insertion requires a masked or sensitive field. Pending values are cleared when the layout or input changes or the confirmation expires.
- **Clipboard:** Passfish attempts to clear values it copies after 30 seconds or earlier expiry. Other software, clipboard history or an interrupted app may retain them.
- **Updates:** Downloads use certificate-validated HTTPS and a pinned SHA-256 checksum. This is not a separate digital signature verification scheme. Passfish does not automatically update its CLI.

## What to be aware of

Sailjail is disabled because Passfish uses a user background service and an optional system keyboard. The app's local permission and executable identity checks are not a complete security boundary against other software running as the same user, concurrent changes to a user-owned executable, privileged software or a compromised operating system. Memory containing credentials cannot be guaranteed to be erased immediately.

The keyboard's app and website suggestions are **not proof of the destination**. Check the actual website address and focused field before inserting credentials. Keep your Sailfish OS and other installed software up to date.

Login metadata edits pass the new title, username and email to the CLI as command arguments, which may be visible to other processes. Never enter secrets in those fields. Use an official Proton Pass client for unsupported or sensitive field edits.

The optional saved session is not an offline vault backup and cannot restore an expired or revoked Proton session. Protect the storage passphrase, Proton session lock code and account recovery information separately.

## Reporting a concern

Contact the maintainer privately with the Passfish version, Sailfish OS version and a description of the problem. Do not include vault contents, account authentication links, tokens, session keys, passwords, TOTP seeds, lock codes or storage passphrases.
