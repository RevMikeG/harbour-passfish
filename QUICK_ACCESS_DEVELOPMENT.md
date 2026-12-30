# Quick access development status

This branch is experimental. Do not install it over a working Passfish session until the UI, backend restart behaviour and security review have been verified on a device.

Quick access holds a copy of the existing Proton session lock code in backend memory for a fixed eight-hour window. Five invalid PIN attempts disable it. The PIN window does not survive a backend restart or reboot; after a full session unlock, it must currently be configured again. It is distinct from the optional Sailfish Secrets backup of the session encryption key.

The UI and backend paths are prototypes. Tests cover synthetic state, expiry, invalid PINs, background gate closure and backend regressions; they do not establish complete IPC security or reliable delivery of background events. Review app/service mutual authentication, process identity reuse, failure handling, keyboard behaviour and credential-memory lifetime before release. Do not log or send PINs, session codes or vault contents.
