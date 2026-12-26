#ifndef PASSFISH_KEYBOARD_CALLER_H
#define PASSFISH_KEYBOARD_CALLER_H

#include <cstdio>
#include <sstream>
#include <string>
#include <sys/stat.h>
#include <sys/sysmacros.h>

namespace KeyboardCaller {
inline bool trustedFile(const struct stat &st) {
    return S_ISREG(st.st_mode) && st.st_uid==0 &&
           !(st.st_mode&0022) && (st.st_mode&0111);
}

// Sailfish's Qt5 booster sets the process title to the invoked application.
// This is supplementary evidence only: command lines can be changed.
inline bool isMaliitCommand(const std::string &cmd) {
    const std::string expected="/usr/bin/maliit-server";
    if(cmd.size()<=expected.size() || cmd.compare(0,expected.size(),expected)!=0)
        return false;
    return cmd.find_first_not_of('\0',expected.size())==std::string::npos;
}

// Match the executable mapping against the installed file's real device/inode,
// never a path substring or arbitrary mapping of a different file.
inline bool isMaliitMapping(const std::string &line,const struct stat &st) {
    if(!trustedFile(st)) return false;
    std::istringstream in(line);
    std::string range,perms,offset,dev,path;
    unsigned long long inode=0;
    if(!(in>>range>>perms>>offset>>dev>>inode) || perms!="r-xp") return false;
    unsigned int maj=0,min=0;
    char extra=0;
    if(std::sscanf(dev.c_str(),"%x:%x%c",&maj,&min,&extra)!=2) return false;
    std::getline(in>>std::ws,path);
    return path=="/usr/bin/maliit-server" &&
        maj==major(st.st_dev) && min==minor(st.st_dev) &&
        inode==static_cast<unsigned long long>(st.st_ino);
}
}
#endif
