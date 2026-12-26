#include "../src/keyboardcaller.h"
#include <cassert>
#include <iostream>

int main() {
    struct stat server={};
    server.st_uid=0;
    server.st_mode=S_IFREG|0755;
    server.st_dev=makedev(0xfe,0);
    server.st_ino=14929;
    const std::string good="7e9fba0000-7e9fba2000 r-xp 00000000 fe:00 14929 /usr/bin/maliit-server";
    assert(KeyboardCaller::isMaliitMapping(good,server));
    assert(!KeyboardCaller::isMaliitMapping(good+" (deleted)",server));
    assert(!KeyboardCaller::isMaliitMapping(good+"-fake",server));
    assert(!KeyboardCaller::isMaliitMapping("7e9fba0000-7e9fba2000 r--p 00000000 fe:00 14929 /usr/bin/maliit-server",server));
    assert(!KeyboardCaller::isMaliitMapping("7e9fba0000-7e9fba2000 r-xp 00000000 fe:01 14929 /usr/bin/maliit-server",server));
    assert(!KeyboardCaller::isMaliitMapping("7e9fba0000-7e9fba2000 r-xp 00000000 fe:00 14930 /usr/bin/maliit-server",server));
    server.st_mode=S_IFREG|0777;
    assert(!KeyboardCaller::isMaliitMapping(good,server));
    server.st_mode=S_IFREG|0755;
    server.st_uid=1000;
    assert(!KeyboardCaller::isMaliitMapping(good,server));
    const std::string cmd="/usr/bin/maliit-server";
    assert(KeyboardCaller::isMaliitCommand(cmd+std::string(4,'\0')));
    assert(!KeyboardCaller::isMaliitCommand(cmd));
    assert(!KeyboardCaller::isMaliitCommand(cmd+"-other"+std::string(1,'\0')));
    assert(!KeyboardCaller::isMaliitCommand(cmd+std::string(1,'\0')+"other"));
    assert(!KeyboardCaller::isMaliitCommand("booster [qt5]"));
    std::cout<<"Keyboard caller identity fixtures passed.\n";
}
