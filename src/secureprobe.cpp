// Disposable native-storage probe. Never reads, exports or changes a Proton session.
#include "secureprobe.h"
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QFile>
#include <QByteArray>
#include <QString>
#include <Secrets/secretmanager.h>
#include <Secrets/secret.h>
#include <Secrets/storesecretrequest.h>
#include <Secrets/storedsecretrequest.h>
#include <Secrets/deletesecretrequest.h>
#include <Secrets/createcollectionrequest.h>
#include <Secrets/deletecollectionrequest.h>
#include <Secrets/result.h>
#include <sys/resource.h>
#include <unistd.h>
#include <cstdio>
#include <cstring>

namespace {
using namespace Sailfish::Secrets;

int failed(const char *operation,const Result &result) {
    // Only dummy probe operations reach this function, never Proton data.
    const QByteArray message=result.errorMessage().left(256).toUtf8();
    std::fprintf(stderr,"FAIL native probe %s (error %d): %s\n",operation,int(result.errorCode()),message.constData());
    return 1;
}

void fingerprint(QByteArray &data) {
    const QByteArray digest=QCryptographicHash::hash(data,QCryptographicHash::Sha256).toHex();
    data.fill(0);
    data.clear();
    std::printf("PASS native probe fingerprint: %s\n",digest.constData());
}
}

int secureProbeMain(int argc,char *argv[],const char *action,bool collection) {
    QCoreApplication app(argc,argv);
    QCoreApplication::setApplicationName("harbour-passfish");
    struct rlimit limit={0,0};
    if(getuid()==0 || setrlimit(RLIMIT_CORE,&limit)!=0) {
        std::fputs("FAIL native probe must run as normal user\n",stderr);
        return 1;
    }
    using namespace Sailfish::Secrets;
    SecretManager manager;
    // A fixed test-only name. No arbitrary read/write interface and no production
    // key or session material is accepted, generated or returned by this command.
    // The native SQLCipher plugin requires 1–31 ASCII alphanumeric characters.
    const QString collectionName=QStringLiteral("PassfishNativeProbeV2");
    const QString encryptedPlugin=SecretManager::DefaultEncryptedStoragePluginName;
    const Secret::Identifier id=collection
        ? Secret::Identifier(QStringLiteral("probe"),collectionName,encryptedPlugin)
        : Secret::Identifier(QStringLiteral("harbour-passfish-native-storage-probe-v1"),
                             QString(),SecretManager::DefaultStoragePluginName);
    if(std::strcmp(action,"write")==0) {
        QFile random(QStringLiteral("/dev/urandom"));
        if(!random.open(QIODevice::ReadOnly)) return 1;
        QByteArray dummy=random.read(32);
        if(dummy.size()!=32) { dummy.fill(0); return 1; }
        if(collection) {
            // Create a dedicated encrypted collection only; do not reuse or
            // overwrite an existing probe or any production collection.
            CreateCollectionRequest create;
            create.setManager(&manager);
            create.setCollectionName(collectionName);
            create.setCollectionLockType(CreateCollectionRequest::DeviceLock);
            create.setStoragePluginName(encryptedPlugin);
            create.setEncryptionPluginName(encryptedPlugin);
            create.setAuthenticationPluginName(SecretManager::DefaultAuthenticationPluginName);
            create.setDeviceLockUnlockSemantic(SecretManager::DeviceLockRelock);
            create.setAccessControlMode(SecretManager::OwnerOnlyMode);
            create.setUserInteractionMode(SecretManager::SystemInteraction);
            create.startRequest();
            create.waitForFinished();
            if(create.result().code()!=Result::Succeeded) {
                dummy.fill(0);
                return failed("collection create",create.result());
            }
        }
        Secret secret(id);
        secret.setType(Secret::TypeBlob);
        secret.setData(dummy);
        StoreSecretRequest request;
        request.setManager(&manager);
        if(collection) {
            // CollectionSecret inherits its encryption and access policy.
            request.setSecretStorageType(StoreSecretRequest::CollectionSecret);
        } else {
            request.setSecretStorageType(StoreSecretRequest::StandaloneDeviceLockSecret);
            request.setDeviceLockUnlockSemantic(SecretManager::DeviceLockRelock);
            request.setAccessControlMode(SecretManager::OwnerOnlyMode);
            request.setEncryptionPluginName(SecretManager::DefaultEncryptionPluginName);
            request.setAuthenticationPluginName(SecretManager::DefaultAuthenticationPluginName);
        }
        request.setUserInteractionMode(SecretManager::SystemInteraction);
        request.setSecret(secret);
        request.startRequest();
        request.waitForFinished();
        if(request.result().code()!=Result::Succeeded) {
            dummy.fill(0);
            return failed("write",request.result());
        }
        fingerprint(dummy);
        return 0;
    }
    if(std::strcmp(action,"read")==0) {
        StoredSecretRequest request;
        request.setManager(&manager);
        request.setIdentifier(id);
        request.setUserInteractionMode(SecretManager::SystemInteraction);
        request.startRequest();
        request.waitForFinished();
        if(request.result().code()!=Result::Succeeded) return failed("read",request.result());
        QByteArray dummy=request.secret().data();
        if(dummy.size()!=32) {
            dummy.fill(0);
            std::fputs("FAIL native probe unexpected value length\n",stderr);
            return 1;
        }
        fingerprint(dummy);
        return 0;
    }
    if(std::strcmp(action,"delete")==0) {
        if(collection) {
            DeleteCollectionRequest request;
            request.setManager(&manager);
            request.setCollectionName(collectionName);
            request.setStoragePluginName(encryptedPlugin);
            request.setUserInteractionMode(SecretManager::SystemInteraction);
            request.startRequest();
            request.waitForFinished();
            if(request.result().code()!=Result::Succeeded) return failed("collection delete",request.result());
            std::puts("PASS native collection probe deleted");
            return 0;
        }
        DeleteSecretRequest request;
        request.setManager(&manager);
        request.setIdentifier(id);
        request.setUserInteractionMode(SecretManager::SystemInteraction);
        request.startRequest();
        request.waitForFinished();
        if(request.result().code()!=Result::Succeeded) return failed("delete",request.result());
        std::puts("PASS native probe deleted");
        return 0;
    }
    return 1;
}
