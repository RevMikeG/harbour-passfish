#ifndef PASSFISH_SECUREPROBE_H
#define PASSFISH_SECUREPROBE_H
int secureProbeMain(int argc,char *argv[],const char *action,bool collection=false);
int secureStableProbeMain(int argc,char *argv[],bool serviceContext=false);
#endif
