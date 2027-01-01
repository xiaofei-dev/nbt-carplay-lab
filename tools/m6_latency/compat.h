/* SPDX-License-Identifier: GPL-3.0-only
 * Win32 host only. Supply POSIX interfaces for the upstream FIFO input test.
 * No vehicle interfaces. Unused system operations are inert. */
#pragma once
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <io.h>
#include <fcntl.h>
#include <string.h>
#include <stdint.h>
#include <errno.h>
__declspec(dllimport) void __stdcall Sleep(unsigned long);
__declspec(dllimport) unsigned long long __stdcall GetTickCount64(void);
#define __attribute__(x)
#define F_OK 0
#define CLOCK_MONOTONIC 1
typedef intptr_t ssize_t;
typedef unsigned pthread_t;
typedef int fd_set;
struct timeval { long tv_sec, tv_usec; };
#define FD_ZERO(x) (*(x)=0)
#define FD_SET(x,y) (*(y)=x)
static int sim;
static long long ticks;
static int clock_gettime(int id, struct timespec *t) {
    long long ms=sim?ticks:(long long)GetTickCount64();
    t->tv_sec=ms/1000; t->tv_nsec=(long)(ms%1000)*1000000; return 0;
}
static void usleep(int usec) { if(sim)ticks+=usec/1000; else Sleep(usec/1000); }
static int pthread_create(pthread_t *t,void *a,void *(*fn)(void *),void *b){*t=0;return 1;}
static void pthread_detach(pthread_t t){}
static int fake_wait(int ms);
static int fake_read(char *buf, unsigned n);
#define access(p,m) (-1)
#define open(p,m) (1)
#define close(fd) ((void)0)
#define read(fd,b,n) fake_read((b),(unsigned)(n))
#define select(n,r,w,e,t) fake_wait((t)->tv_usec/1000)
