# Passfish 1.0.0

The first major release of Passfish, an independent native Proton Pass client for Sailfish OS.

## Features

- Browse and search Proton Pass vaults, logins, secure notes and email aliases.
- Reveal and copy passwords and existing authentication codes with time limits.
- Create logins, secure notes and hide-my-email aliases, including aliases generated when creating a login.
- Generate random passwords and passphrases.
- Edit supported login metadata and move logins to trash.
- Sign in through Proton's browser authentication and lock or unlock the session within Passfish.
- Optionally remember your session across phone restarts using Sailfish Secrets and a separate storage passphrase.
- Install an official, checksum-verified Proton Pass CLI directly from the app.
- Insert usernames, email addresses, passwords and TOTP codes with the optional Passfish keyboard. It stays selected until you switch back manually, making multi-page sign-ins easier.
- Native Sailfish menus with up to four actions.

## Installation and upgrade

Package: `harbour-passfish-1.0.0-1.aarch64.rpm`

Requires an aarch64 Sailfish OS 5.2 device, compatible system libraries, internet access and a Proton account with Proton Pass access. Passfish uses official Proton Pass CLI 2.8.2.

Follow the [complete user guide](README.md) to install the RPM, enable the background service, install the CLI, sign in and configure session restoration and keyboard access.

When upgrading, close Passfish and select the normal keyboard before installing the RPM over the previous version. Reboot to load the new components and restore your existing session or sign in. Optional keyboard access must be enabled again after a backend restart.

## Important information

Passfish is unofficial and is not affiliated with Proton. It is not a replacement for every feature of Proton Pass or Proton Authenticator. Use an official client for passkeys, unsupported item types, unsupported edits and advanced alias management.

The application has not undergone an independent security audit and uses a background service outside Sailjail. Keep your account recovery information and access to an official client. See [Security and privacy](SECURITY.md).

Licence: GPL-3.0-or-later.
