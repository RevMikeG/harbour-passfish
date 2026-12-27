# Passfish

**A native Proton Pass client for Sailfish OS.**

Access your Proton Pass vaults, create logins and email aliases, generate passwords, use authentication codes and insert credentials directly from the Passfish keyboard.

Passfish is an independent, unofficial application using the official [Proton Pass CLI](https://protonpass.github.io/pass-cli/). It is not affiliated with or endorsed by Proton.

## Getting started

### Requirements

- An aarch64 Sailfish OS device with Sailfish OS 5.2 and compatible system libraries (including Sailfish Secrets, Qt 5 and Python 3).
- An internet connection and a Proton account with access to Proton Pass.
- Developer mode enabled if installing the RPM through the terminal.
- An active user session with access to the normal Sailfish browser.

Passfish 1.0.0 uses Proton Pass CLI 2.8.2 for Linux aarch64. The app can download and verify this version for you. The availability of some features, particularly aliases, depends on your Proton account.

### Install Passfish

1. Download `harbour-passfish-1.0.0-1.aarch64.rpm` to your phone.
2. Install the RPM using your package installer. Alternatively, if the file is in your Downloads folder, open Terminal and run:

   ```sh
   devel-su rpm -Uvh ~/Downloads/harbour-passfish-1.0.0-1.aarch64.rpm
   ```

3. As your normal phone user (not root), start and enable the Passfish background service:

   ```sh
   systemctl --user daemon-reload
   systemctl --user enable --now passfish-backend.service
   ```

   The service handles requests from the app and keyboard. Enabling it allows it to start with your Sailfish user session.
4. Open **Passfish** from the app launcher.
5. If prompted, tap **Install Proton Pass CLI** and wait for installation to complete. You can also find this option under the Vaults pull-down menu > **Settings**. The official CLI is downloaded over HTTPS, checked against its pinned SHA-256 checksum and installed in your private user directory. Existing compatible, verified installations are accepted.
6. Once installation is complete, **Settings > Proton Pass CLI** shows **Verified 2.8.2**.

The CLI is not automatically updated. Do not replace it with an arbitrary version; install a compatible Passfish update when available.

### Sign in

1. On **Vaults**, tap **Sign in**, or choose **Sign in** from the pull-down menu.
2. Tap **Open Proton sign-in** when offered. Your browser opens Proton's account sign-in page.
3. Sign in to your Proton account there and complete any required two-factor authentication.
4. Return to Passfish. Enter your Proton Pass extra password if the app requests one and tap **Continue**.
5. After authentication, your vaults become available. Tap **Refresh** if necessary.

Your Proton account password is entered on Proton's sign-in website, not in a Passfish login form. Never share an authentication link or code.

### Set up a session lock

From the Vaults pull-down menu, select **Settings > Set session lock**. Follow the prompts to enter and confirm a session lock code. If a lock already exists, you do not need to create another.

Return to **Vaults**, tap **Unlock session**, enter your existing session lock code and tap **Continue**.

- **Lock session** in the Vaults pull-down menu locks access.
- Passfish also locks its access gate after approximately five minutes without successful activity.
- Closing the app does not sign you out; you may need to unlock again when reopening it.
- The Proton session can expire or be revoked, in which case a fresh browser sign-in is required.

### Remember your session across reboots

By default, restarting the backend or device can require a new Proton sign-in. You can optionally save the session's encryption key in Sailfish Secrets so that you can restore an existing session.

1. Sign in, set a session lock and unlock Passfish.
2. Open **Settings > Remember session**.
3. Choose and confirm a separate, strong storage passphrase in the Sailfish security dialogue.
4. Confirm that **Remember session across reboots** shows **Enabled**.

When you next restart your phone:

1. Open Passfish and tap **Restore saved session** on the Vaults page.
2. Enter the custom Sailfish storage passphrase when prompted.
3. Enter your existing Proton session lock code, then tap **Continue**.
4. Refresh the vault list if needed.

The two passphrases serve different purposes: the storage passphrase protects the saved session key, and the Proton lock code unlocks the session. Remembering the session does not bypass the lock or extend Proton's session lifetime.

To stop remembering the session, choose **Settings > Forget saved session** and complete the Sailfish security dialogue. This removes the saved key, not your Proton vaults. If a previous backup remains after an interrupted removal, use **Settings > Remove previous backup** from the pull-down menu. If restoration fails and the backup is no longer usable, forget it and sign in again.

To end your Proton session, choose **Sign out** from the Vaults pull-down menu. If a backup exists, Passfish may ask you to restore it and remove it before signing out. Keep your account recovery methods available.

## Using your vaults

Tap a vault to open its items. Use **Search items** to filter by title or item type. Enable **Show aliases only** to display email aliases. Search applies to the selected vault, not all vaults.

Pull down from the items list to access **Refresh**, **New login**, **New secure note** and **New email alias**.

### View a login

Tap an existing login to see its available username, email and website.

- Tap **Copy username** or **Copy email** to copy the corresponding value.
- Tap **Reveal for 15 seconds** to display the password. Tap **Hide password** to hide it sooner.
- While the password is revealed, tap **Copy password** to copy it.
- If the login has a supported primary TOTP authentication code, tap **Show authentication code** to display the current code and countdown. Tap **Copy authentication code** to copy it, or **Hide authentication code** to hide it.

Passwords, notes and authentication codes are hidden when you leave the detail view or the app is backgrounded. Passfish attempts to clear its own clipboard contents after 30 seconds (earlier for expiring authentication codes). Clipboard history and other apps may retain copies.

### Create a login

1. Open the vault where you want to save the login.
2. Pull down and choose **New login**.
3. Enter a title, username or email, password and an optional website.
4. To generate a password, choose the length (16–64 characters), whether to include numbers, uppercase letters and symbols, then tap **Generate password**. Alternatively, enable **Generate a passphrase**, choose 4–10 words and tap **Generate password**.
5. Tap **Save login**. Refresh the vault if necessary.

Keep the app in the foreground while completing the form; unfinished forms are cleared for privacy when you leave or background the app.

### Edit or remove a login

Open a login and use **Edit login** from the pull-down menu. You can change its title, username and email, then tap **Save changes**. These values are passed to the CLI as command arguments and may be visible to other processes, so do not enter secret material in these fields.

Password, website, note, passkey and authentication code editing are not available here; use an official Proton Pass client for those changes.

To remove a login, choose **Move to trash** from its pull-down menu. You can cancel during the confirmation countdown. Use an official Proton Pass client to restore or permanently delete a trashed item.

### Create or read a secure note

1. Open a vault and choose **New secure note** from the pull-down menu.
2. Enter a title and note, then tap **Save note**.
3. To read an existing note, open it and tap **Reveal note for 30 seconds**. Tap **Hide note** to hide it sooner.

Editing or deleting existing secure notes is not available in Passfish.

## Email aliases

Passfish uses your Proton Pass session to create hide-my-email aliases. A separate SimpleLogin API key is not required.

### Create a standalone alias

1. Open a vault and choose **New email alias** from the pull-down menu.
2. Enter an alias prefix of 1–32 letters, numbers or hyphens, starting and ending with a letter or number. Use a public prefix, not a secret.
3. Tap **Create alias**. Proton selects an available domain and forwarding mailbox.
4. Tap **Copy alias**, **Use in new login** or **Done**.

### Create an alias while creating a login

In **New login**, enable **Create an email alias**, enter a prefix and tap **Create and use alias**. The generated address is placed in the Email field. Complete the other fields and select **Save login**.

An existing alias can also be opened from the item list. Tap **Copy alias** or **Use in new login**.

An alias is created immediately as its own server-side item. Cancelling a login draft does not delete an already created alias. After an interrupted or uncertain creation, check the vault before attempting to create it again.

Use **Open SimpleLogin** on an alias detail page to open the SimpleLogin dashboard. Manage forwarding mailboxes, custom domains, disabling or deleting aliases and reverse aliases in the official Proton Pass or SimpleLogin service. Passfish does not change those settings.

## Passfish keyboard

The Passfish keyboard is an optional native Sailfish input layout. It lets you insert one credential field at a time into the focused input without copying it to the system clipboard.

### Enable the keyboard

1. In Sailfish **Settings > Text input > Keyboards**, enable **Passfish** alongside your normal keyboard. If it is not listed after installation, restart the phone or run:

   ```sh
   systemctl --user restart maliit-server.service
   ```

2. Open Passfish, configure a session lock if necessary and unlock it.
3. In the Vaults pull-down menu, choose **Settings > Enable keyboard access**.
4. This locks the existing session. Unlock it again from the app or enter the existing session lock code on the Passfish keyboard.

Keyboard access is opt-in and must be enabled again after the Passfish background service restarts or after a new sign-in. After a reboot, restore a remembered session in Passfish before enabling the keyboard. The mini keyboard supports printable ASCII for session codes and search; enter other lock codes in the main app.

### Insert a credential

1. Open the website or app where you want to sign in and tap the input field.
2. Switch to the Passfish keyboard using Sailfish's keyboard selector (long-press the space bar or use your normal keyboard-switching gesture).
3. Tap **Refresh** if necessary, then unlock the session if prompted.
4. Choose a vault or **All logins**. Use **Search** to enter a login title or vault name; tap **Search** again to see the results. **All logins** loads up to 40 vaults and 10,000 login entries, and you can tap **Stop** to search what has already loaded.
5. Select the correct login and tap **Username**, **Email**, **Password** or **TOTP**.
6. Check the focused input and active destination, then tap **Insert** for the selected field. Each field requires its own confirmation. Passwords can only be inserted into masked/sensitive fields.
7. For multi-page sign-ins, tap Next in the website or app, focus the password field and select the password in Passfish. The keyboard does not automatically switch back after insertion. If the keyboard was closed between pages, select the login again if necessary.
8. Tap **ABC** whenever you want to return to your normal keyboard.

Confirmation expires after ten seconds or the TOTP expiry, whichever comes first. Changes to the focused input or keyboard can invalidate a pending insertion. Passfish does not submit login forms automatically.

### Find the right login

**Suggested** entries may be ranked using the foreground native app name. **Recent** entries reflect recently selected login fields while the session remains unlocked.

For Sailfish Browser, **Saved tab** may show the browser's saved website origin. Select a vault or **All logins**, then tap **Check URLs** to compare saved login URLs in batches. Exact origin matches are labelled **URL match**. Repeat the action to check more entries.

These are convenience hints, not verified app or website associations. Always check the actual website address and focused field yourself, especially before inserting a password or code. Compatibility with individual native and Android apps varies.

To disable keyboard access, open **Passfish > Settings > Disable keyboard access**.

## Updating Passfish

If you want to restore your existing session afterwards, configure **Remember session** first. Switch to your normal keyboard and close Passfish before installing a new RPM. Install the new package over the existing one; do not uninstall it or delete its session directory.

Reboot the phone after upgrading to load all new components. Then open Passfish, restore or sign in if required, and re-enable keyboard access if you use it.

## Troubleshooting

| Message or issue | What to do |
| --- | --- |
| Backend unavailable | Run `systemctl --user enable --now passfish-backend.service` as your ordinary user, then reopen Passfish. |
| CLI missing or unverified | Check your connection and choose **Install Proton Pass CLI**. Do not disable executable verification. |
| Session already has a lock | Use **Unlock session** with your existing lock code rather than creating another. |
| Session expired or cannot be restored | Forget an unusable backup from Settings and sign in to Proton again. |
| Keyboard access disabled | Unlock Passfish, enable keyboard access in Settings and unlock again. |
| Keyboard not in the selector | Enable Passfish under Sailfish **Settings > Text input > Keyboards**; restart the keyboard service or reboot. |
| Unauthorized backend client after an upgrade | Close Passfish and switch to the normal keyboard. Use the procedure below. |
| Request failed during a save or alias creation | Refresh the appropriate vault to check whether the change succeeded before retrying. |

If the keyboard reports **Unauthorized backend client** after an update, an older keyboard bridge may still be running. Close Passfish, switch to the standard keyboard and run these commands as your normal phone user:

```sh
pkill -f '^/usr/bin/harbour-passfish --keyboard-bridge$'
systemctl --user restart maliit-server.service
```

Reopen Passfish and try again. This reloads the keyboard components without restarting your authenticated Passfish backend. If the problem persists, reboot the phone and restore your session. Do not loosen permissions or caller checks.

For graphical sign-in or session-lock problems, the following recovery commands open the equivalent interactive operation in Terminal:

```sh
harbour-passfish --service-login
harbour-passfish --service-create-lock
harbour-passfish --service-unlock
harbour-passfish --service-logout
```

Run only the command relevant to the problem and follow its prompts. Never put a password, lock code, storage passphrase or token in a command argument.

## Important limitations and privacy

Passfish is an independent third-party client. It supports logins, secure notes, aliases and existing primary TOTP codes, not every Proton Pass feature. It does not provide passkey management, complete vault administration, authentication code enrolment or every item type. It is not a standalone Proton Authenticator client.

Passfish requires the background user service and internet access for normal vault operations. The optional remembered session is not an offline copy of the whole vault.

Passfish has not undergone an independent security audit. Sailjail is disabled to support its backend and keyboard integration. Use it at your own discretion; keep access to an official Proton client and your account recovery information. See [Security and privacy](SECURITY.md) for more information.

## Licence and acknowledgements

Passfish is licensed under [GPL-3.0-or-later](COPYING).

The application uses the official Proton Pass CLI. Keyboard integration was informed by [keepass-kbd](https://github.com/solboki/keepass-kbd); the saved website hint was inspired by [FUTO keyboard for Sailfish](https://github.com/HtheB/futo-keyboard-sailfish).

Proton Pass and SimpleLogin are products of their respective owners. Passfish is not affiliated with Proton.
