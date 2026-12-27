// Explicit opt-in Proton key backup/restore. No key bytes leave native
// Secrets or the private kernel session ring except transient process memory.
#include "nativekey.h"
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QByteArray>
#include <Secrets/secretmanager.h>
#include <Secrets/secret.h>
#include <Secrets/createcollectionrequest.h>
#include <Secrets/deletecollectionrequest.h>
#include <Secrets/storesecretrequest.h>
#include <Secrets/storedsecretrequest.h>
#include <Secrets/result.h>
#include <linux/keyctl.h>
#include <sys/syscall.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace {
using namespace Sailfish::Secrets;
const QString collection=QStringLiteral("PassfishSessionKeyV1");
const QString markerName=QStringLiteral("passfish-native-restore-v1");
const QByteArray magic("PFSK1",5);
struct Sensitive {
    QByteArray data;
    ~Sensitive() { data.fill(0); data.clear(); }
};

int failure(const char *stage) {
    std::fprintf(stderr,"FAIL native Proton key %s\n",stage);
    return 1;
}
int failure(const char *stage,const Result &result) {
    // Never print native daemon error text or fingerprints for real keys.
    std::fprintf(stderr,"FAIL native Proton key %s (error %d)\n",stage,int(result.errorCode()));
    return 1;
}
bool ownerFile(const QByteArray &path, bool directory) {
    struct stat st;
    return lstat(path.constData(),&st)==0 && st.st_uid==getuid()
        && (directory ? S_ISDIR(st.st_mode) && !(st.st_mode&0077) : S_ISREG(st.st_mode));
}
bool markerRead(const QByteArray &path,QByteArray &nonce) {
    int fd=open(path.constData(),O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0) return false;
    struct stat st;
    char buf[32];
    bool ok=fstat(fd,&st)==0 && S_ISREG(st.st_mode) && st.st_uid==getuid()
        && !(st.st_mode&0077) && st.st_size==32
        && read(fd,buf,sizeof(buf))==ssize_t(sizeof(buf));
    close(fd);
    if(ok) nonce=QByteArray(buf,sizeof(buf));
    return ok;
}
bool syncDirectory(const QByteArray &dir) {
    int fd=open(dir.constData(),O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0) return false;
    const bool ok=fsync(fd)==0;
    close(fd);
    return ok;
}
bool markerDelete(const QByteArray &path,const QByteArray &dir) {
    if(unlink(path.constData())!=0) return errno==ENOENT;
    return syncDirectory(dir);
}
bool markerWrite(const QByteArray &path,const QByteArray &nonce,const QByteArray &dir) {
    int fd=open(path.constData(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(fd<0) return false;
    bool ok=write(fd,nonce.constData(),size_t(nonce.size()))==nonce.size() && fsync(fd)==0;
    if(close(fd)!=0) ok=false;
    if(ok) ok=syncDirectory(dir);
    if(!ok) markerDelete(path,dir);
    return ok;
}
bool directMember(long id) {
    int32_t ids[1024];
    long size=syscall(SYS_keyctl,KEYCTL_READ,long(KEY_SPEC_SESSION_KEYRING),ids,sizeof(ids));
    if(size<0 || size>long(sizeof(ids)) || size%sizeof(ids[0])) return false;
    for(long i=0;i<size/long(sizeof(ids[0]));++i)
        if(ids[i]==id) return true;
    return false;
}
long search(const QByteArray &name) {
    return syscall(SYS_keyctl,KEYCTL_SEARCH,long(KEY_SPEC_SESSION_KEYRING),"user",name.constData(),0L);
}
bool validPayload(const QByteArray &raw) {
    if(raw.size()==32) return true; // older CLI keyring raw-byte format
    if(raw.size()!=43) return false;
    for(char c:raw)
        if(!((c>='A' && c<='Z')||(c>='a' && c<='z')||(c>='0' && c<='9')||c=='-'||c=='_'))
            return false;
    Sensitive decoded;
    decoded.data=QByteArray::fromBase64(raw,QByteArray::Base64UrlEncoding);
    return decoded.data.size()==32
        && decoded.data.toBase64(QByteArray::Base64UrlEncoding|QByteArray::OmitTrailingEquals)==raw;
}
bool readKey(long id,Sensitive &raw) {
    if(id<0 || !directMember(id)) return false;
    const long size=syscall(SYS_keyctl,KEYCTL_READ,id,nullptr,0L);
    if(size!=32 && size!=43) return false;
    raw.data.resize(int(size));
    return syscall(SYS_keyctl,KEYCTL_READ,id,raw.data.data(),size)==size && validPayload(raw.data);
}
bool absent(const QByteArray &name) {
    const long id=search(name);
    return id<0 && errno==ENOKEY;
}
}

int nativeKeyMain(int argc,char *argv[]) {
    // One stable invocation, matching the successfully tested service context.
    char input[32]={0};
    if(!std::fgets(input,sizeof(input),stdin)) return 1;
    const bool backup=std::strcmp(input,"backup\n")==0;
    const bool restore=std::strcmp(input,"restore\n")==0;
    const bool forget=std::strcmp(input,"forget\n")==0;
    if(!backup && !restore && !forget) return 1;
    struct stat in,out;
    struct rlimit limit={0,0};
    if(getuid()==0 || fstat(STDIN_FILENO,&in)!=0 || !S_ISFIFO(in.st_mode)
       || fstat(STDOUT_FILENO,&out)!=0 || !S_ISFIFO(out.st_mode)
       || setrlimit(RLIMIT_CORE,&limit)!=0)
        return failure("requires private backend pipes and regular user");
    umask(0077);
    QCoreApplication app(argc,argv);
    QCoreApplication::setApplicationName("harbour-passfish");
    const QString dir=QDir::homePath()+QStringLiteral("/.local/share/harbour-passfish/service-session");
    const QByteArray dirBytes=QFile::encodeName(dir);
    if(!ownerFile(dirBytes,true)) return failure("unsafe session directory");
    // Keep our marker outside the directory managed by Proton CLI.
    const QString appDir=QDir::homePath()+QStringLiteral("/.local/share/harbour-passfish");
    const QByteArray appBytes=QFile::encodeName(appDir);
    if(!ownerFile(appBytes,true)) return failure("unsafe app directory");
    const QString stateDir=appDir+QStringLiteral("/native-state");
    const QByteArray stateBytes=QFile::encodeName(stateDir);
    if(mkdir(stateBytes.constData(),0700)==0) {
        if(!syncDirectory(appBytes)) return failure("sync native state directory");
    } else if(errno!=EEXIST) return failure("create native state directory");
    if(!ownerFile(stateBytes,true)) return failure("unsafe native state directory");
    const QByteArray marker=QFile::encodeName(stateDir+QStringLiteral("/")+markerName);
    const QByteArray oldMarker=QFile::encodeName(dir+QStringLiteral("/")+markerName);
    const QString plugin=SecretManager::DefaultEncryptedStoragePluginName;
    const Secret::Identifier identifier(QStringLiteral("localkey"),collection,plugin);
    SecretManager manager;
    if(forget) {
        if(!markerDelete(marker,stateBytes) || !markerDelete(oldMarker,dirBytes))
            return failure("disable restore");
        DeleteCollectionRequest request;
        request.setManager(&manager);
        request.setCollectionName(collection);
        request.setStoragePluginName(plugin);
        request.setUserInteractionMode(SecretManager::SystemInteraction);
        request.startRequest(); request.waitForFinished();
        if(request.result().code()!=Result::Succeeded) return failure("forget",request.result());
        std::puts("PASS native Proton key backup removed");
        return 0;
    }
    // PROTON_PASS_SESSION_DIR selects the parent; Proton appends .session
    // and derives the scoped key name from that canonical subdirectory.
    const QString cliDir=dir+QStringLiteral("/.session");
    if(!ownerFile(QFile::encodeName(cliDir),true))
        return failure("unsafe or missing CLI session directory");
    if(!ownerFile(QFile::encodeName(cliDir+QStringLiteral("/session.json")),false))
        return failure("no existing Proton session");
    const QString canonical=QFileInfo(cliDir).canonicalFilePath();
    if(canonical.isEmpty()) return failure("session path");
    const QByteArray scoped="cli-local-key:"+QCryptographicHash::hash(canonical.toUtf8(),QCryptographicHash::Sha256).toHex();
    // Keep existing record indices stable; 2 is confirmed on CLI 2.8.2.
    const QByteArray names[3]={"keyring:ProtonPassCLI@"+scoped,
                               "keyring-rs:"+scoped+"@ProtonPassCLI",
                               "keyring:"+scoped+"@ProtonPassCLI"};
    QByteArray nonce;
    if(backup) {
        struct stat st;
        if(lstat(marker.constData(),&st)==0 || errno!=ENOENT)
            return failure("backup already enabled or marker inaccessible");
        long id=-1;
        int index=-1;
        for(int i=0;i<3;++i) {
            const long found=search(names[i]);
            if(found<0) {
                if(errno!=ENOKEY) return failure("kernel search");
                continue;
            }
            if(index>=0) return failure("expected exactly one scoped kernel key");
            id=found;
            index=i;
        }
        if(index<0) return failure("expected exactly one scoped kernel key");
        Sensitive raw, record;
        if(!readKey(id,raw)) return failure("scoped kernel key not directly accessible or unsupported format");
        QFile random(QStringLiteral("/dev/urandom"));
        if(!random.open(QIODevice::ReadOnly) || (nonce=random.read(32)).size()!=32)
            return failure("random marker");
        record.data=magic+nonce+QByteArray(1,char('0'+index))+raw.data;
        CreateCollectionRequest create;
        create.setManager(&manager);
        create.setCollectionName(collection);
        create.setCollectionLockType(CreateCollectionRequest::CustomLock);
        create.setStoragePluginName(plugin);
        create.setEncryptionPluginName(plugin);
        create.setAuthenticationPluginName(SecretManager::DefaultAuthenticationPluginName);
        create.setCustomLockUnlockSemantic(SecretManager::CustomLockAccessRelock);
        create.setAccessControlMode(SecretManager::OwnerOnlyMode);
        create.setUserInteractionMode(SecretManager::SystemInteraction);
        create.startRequest(); create.waitForFinished();
        if(create.result().code()!=Result::Succeeded) return failure("collection create",create.result());
        Secret secret(identifier);
        secret.setType(Secret::TypeBlob);
        secret.setData(record.data);
        StoreSecretRequest request;
        request.setManager(&manager);
        request.setSecretStorageType(StoreSecretRequest::CollectionSecret);
        request.setSecret(secret);
        request.setUserInteractionMode(SecretManager::SystemInteraction);
        request.startRequest(); request.waitForFinished();
        if(request.result().code()!=Result::Succeeded) return failure("backup",request.result());
        if(!markerWrite(marker,nonce,stateBytes)) return failure("enable restore marker (backup disabled)");
        std::puts("PASS native Proton key backed up");
        return 0;
    }
    if(!markerRead(marker,nonce)) return failure("backup not enabled for this session");
    for(const QByteArray &name:names)
        if(!absent(name)) return failure("kernel key already present or search failed; no overwrite");
    StoredSecretRequest request;
    request.setManager(&manager);
    request.setIdentifier(identifier);
    request.setUserInteractionMode(SecretManager::SystemInteraction);
    request.startRequest(); request.waitForFinished();
    if(request.result().code()!=Result::Succeeded) return failure("restore",request.result());
    Sensitive record, raw;
    record.data=request.secret().data();
    if((record.data.size()!=70 && record.data.size()!=81)
       || !record.data.startsWith(magic+nonce)) return failure("backup marker mismatch");
    const int index=record.data.at(37)-'0';
    if(index<0 || index>2) return failure("unsupported key name");
    raw.data=record.data.mid(38);
    if(!validPayload(raw.data)) return failure("unsupported key format");
    // Recheck after the interactive prompt. Never replace an existing key.
    for(const QByteArray &name:names)
        if(!absent(name)) return failure("kernel key appeared; no overwrite");
    const long id=syscall(SYS_add_key,"user",names[index].constData(),raw.data.constData(),
                          size_t(raw.data.size()),long(KEY_SPEC_SESSION_KEYRING));
    if(id<0) return failure("kernel restore");
    // Possessors have full access; owner outside this ring has view only.
    if(syscall(SYS_keyctl,KEYCTL_SETPERM,id,0x3f010000L)<0 || !directMember(id)) {
        syscall(SYS_keyctl,KEYCTL_UNLINK,id,long(KEY_SPEC_SESSION_KEYRING));
        return failure("kernel restore permissions");
    }
    // Verify restored bytes through the kernel before reporting success.
    Sensitive check;
    if(!readKey(id,check) || check.data!=raw.data) {
        syscall(SYS_keyctl,KEYCTL_UNLINK,id,long(KEY_SPEC_SESSION_KEYRING));
        return failure("kernel restore verification");
    }
    std::puts("PASS native Proton key restored");
    return 0;
}
