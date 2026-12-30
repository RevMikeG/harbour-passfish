#pragma once
class QLocalSocket;
// Experimental, synchronous systemd attestation; never send credentials if false.
bool passfishTrustedQuickService(QLocalSocket *socket);
