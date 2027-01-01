/* SPDX-License-Identifier: GPL-3.0-only
 * Replay through the actual 227 input_thread, not a port of wheel_flush.
 * Every FIFO read and returned backlog is deterministic. */
#include "compat.h"
#if STOCK
#define M6_WHEEL_SINGLE 0
#endif
#define main original_checks
#include "test_input_host.c"
#undef main
#include "fifo_probe.h"
#include "decoder_probe.h"
static int interrupted, spurious_read;
static int cursor, total, retries, errors;
static long long release;
static int closed,acked,rt,spacing,highwater,group_ms,group_phase,preload_ms;
static unsigned char seen;
static long long due[32];
static void model(void){
    if(!closed)return;
    for(;seen<g_count;seen++){
        long long when=g_sent[seen].at+rt;
        if(seen&&when<due[seen-1]+spacing)when=due[seen-1]+spacing;
        due[seen]=when;
        if((int)seen+1-acked>highwater) highwater=seen+1-acked;
    }
    long long cutoff=ticks;
    if(group_ms)cutoff-=(ticks-10000+group_phase)%group_ms;
    while(acked<(int)seen && due[acked]<=cutoff)++acked;
    g_backlog=(int)seen-acked+(ticks-10000<preload_ms?6:0);
}
static struct event { long long at; const char* line; } ev[12];
static void init(int pending, int until){
    ticks=10000;
    g_home_due=g_dashboard=g_home_asked=0;
#if !STOCK
    last_turn_ms=turn_gap_ms=0;
    wheel_sample_ms=wheel_peak=0;
#endif
    g_opt.wireless=0;
    release=ticks+until; g_backlog=pending;
    cursor=total=retries=g_count=0;
    g_wheel=0;g_wheel_held=0;
    g_select=g_back=g_home=0;g_opt.knob_invert=0;
    g_opt.input="synthetic-fifo";
}
static void add(int offset,const char* l){ev[total].at=ticks+offset;ev[total++].line=l;}
static void advance(long long t){
    if(t>ticks)ticks=t;
    if(closed) model(); else if(ticks>=release)g_backlog=0;
}
static int fake_wait(int ms){
    model();
    if(interrupted==1){interrupted=2; errno=EINTR;return -1;}
    if(ms<=0||ms>40||++retries>500)exit(81);
    if(cursor<total && ev[cursor].at<=ticks+ms) {advance(ev[cursor].at); return 1;}
    advance(ticks+ms);
    return 0;
}
static int fake_read(char* buf,unsigned n){
    model();
    if(cursor==total){ if(g_wheel && interrupted==2)spurious_read=1; return 0; }
    struct event e=ev[cursor++];
    advance(e.at);
    size_t sz=strlen(e.line);
    if(sz>n)exit(82);
    memcpy(buf,e.line,sz);return (int)sz;
}
static void expect(int ok,const char* name){
    if(!ok){if(errors<5)fprintf(stderr,"failed: %s, t=%lld, n=%u\n",name,ticks,g_count);++errors;}
}
static void run_input(void){input_thread(0);expect(!g_wheel && cursor==total,"drain");}
static void single(int pending,int duration){
    init(pending,duration);
    add(0,"R 65536 1\n");run_input();
    int waited=(int)(g_sent[0].at-10000);
    int ready=pending<=4?0:duration>1000?1000:duration;
    expect(g_count==2 && knob_is(0,0,0,0,1) && knob_is(1,0,0,0,0),"rotation");
    expect(waited>=ready && waited<=1000 && waited-ready<=39,"bounds");
    if(ready==0)expect(waited==0,"unloaded");
    if(!STOCK && M6_WHEEL_SINGLE && pending>4 && ready>0 && ready<=160)expect(waited-ready<=9,"fast single");
    if(pending==5) printf("D %d %d %d\n",duration,waited,retries);
}
static uint32_t seed=451;
static unsigned draw(void){seed=seed*1664525u+1013904223u;return seed>>8;}
static void stress(void){
    /* Same sign bursts then press and release. Backlog is an externally imposed stall,
     * not computed from HID sends. Deliberately vary arrival times and split batches. */
    int pending=(int)(draw()%26), dur=(int)(draw()%1501);
    init(pending,dur);
    int n=1+draw()%8, dir=(draw()&1)?1:-1, t=0, sum=0;
    g_opt.knob_invert=draw()&1;
    for(int i=0;i<n;++i){
        add(t,dir==1?"R 65536 1\n":"R 65536 -1\n");
        t+=1+draw()%120;
    }
    add(t,"K 23 1\n");add(t+15,"K 23 0\n");run_input();
    expect(g_count>=4 && g_count<=18 && g_count%2==0,"batch count");
    for(unsigned j=0;j+2<g_count;j+=2){
        int step=(signed char)g_sent[j].r[3];
        expect(step && knob_is(j,0,0,0,step) && knob_is(j+1,0,0,0,0),"turn before key");
        sum+=step;
    }
    expect(sum==(g_opt.knob_invert?-dir:dir)*n,"steps");
    expect(knob_is(g_count-2,1,0,0,0) && knob_is(g_count-1,0,0,0,0),"push order");
    expect(g_sent[g_count-2].at==10000+t,"push not delayed");
}
static void feedback(int interval,int response,int serial,int variable,int radio){
    init(0,0);
    closed=1;seen=0;acked=highwater=0;rt=response;spacing=serial;
    g_opt.wireless=radio;
    int t=0;
    for(int i=0;i<12;++i) {
        add(t,"R 65536 1\n");
        int gap=interval;
        if(variable) {
            gap=interval/2+(int)(draw()%(interval+1));
            if(draw()%10==0)gap+=40+(int)(draw()%180);
        }
        t+=gap;
    }
    run_input();
    int sum=0,max_wait=0;
    for(unsigned j=0;j<g_count;j+=2){
        int step=(signed char)g_sent[j].r[3];
        int wait=(int)(g_sent[j].at-ev[sum].at);
        expect(wait>=0,"causal");
        expect(step>0 && knob_is(j,0,0,0,step) && knob_is(j+1,0,0,0,0),"feedback pair");
        if(wait>max_wait)max_wait=wait;
        sum+=step;
    }
    expect(sum==12 && g_count<=24 && highwater<=6,"feedback guard");
    printf("%c %d %d %d %d %d %u %lld %d\n",preload_ms?'P':group_ms?'B':radio?'W':variable?'J':'F',interval,response,serial,max_wait,highwater,g_count,g_sent[g_count-2].at-ev[11].at,retries);
    closed=0;g_opt.wireless=0;
}
int main(void){
    if(original_checks()) return 2;
    sim=1;
    for(int d=0;d<=1200;d++){
        single(0,d);single(4,d);single(5,d);single(20,d);
    }
    for(int i=0;i<25000;++i) stress();
    init(8,4000);add(0,"R 65536 1\n");add(4,"R 65536 -1\n");add(1500,"R 65536 1\n");
    run_input();
    expect(g_count==2 && knob_is(0,0,0,0,1),"reversal");
    expect(g_sent[0].at==11500,"cancelled turns must not restart the hold deadline");
    printf("reversal_wait=%lld\n",g_sent[0].at-11500);
    init(10,4000);add(0,"R 65536 1\n");add(13,"K 4 1\n");add(15,"K 4 0\n");
    run_input();
    expect(g_count==4 && knob_is(0,0,0,0,1) && knob_is(2,4,0,0,0) && knob_is(3,0,0,0,0),"back");
    expect(g_sent[0].at==10013,"forced by back");
    init(1,0); add(0,"R 65536 1\n"); add(51,"R 65536 -1\n");run_input();
    expect(g_count==4 && knob_is(0,0,0,0,1) && knob_is(2,0,0,0,-1),"unloaded reversal");
    for(int i=15;i<=200;i+=5)
        for(int latency=10;latency<=300;latency+=5)
            for(int space=1;space<=61;space+=10)feedback(i,latency,space,0,0);
    for(int c=0;c<32000;c++){
        int dt=15+draw()%181;
        int latency=1+draw()%350;
        int service=1+draw()%71;
        feedback(dt,latency,service,1,0);
        if(c<500)feedback(dt,latency,service,1,1);
    }
    init(0,0); add(0,"K 3 1\n"); add(30,"K 3 0\n"); run_input();
    expect(g_count==4 && knob_is(0,2,0,0,0) && knob_is(2,4,0,0,0) && g_sent[2].at==10710,"menu then back");
    init(0,0); add(0,"K 3 1\n"); add(40,"K 23 1\n"); add(43,"K 23 0\n"); run_input();
    expect(g_count==4 && knob_is(2,1,0,0,0) && !g_home_due,"menu cancelled by push");
    init(7,24);interrupted=1;add(0,"R 65536 1\n");input_thread(0);interrupted=0;
    printf("select_spurious_read=%d\n",spurious_read);
    expect(STOCK ? spurious_read && !g_count : !spurious_read && g_count==2,"interruption handled");
    for(int c=0;c<30000;++c){
        int dt=12+draw()%140;
        int latency=1+draw()%100;
        int service=1+draw()%12;
        group_ms=30+draw()%301;
        group_phase=draw()%group_ms;
        feedback(dt,latency,service,1,0);
    }
    group_ms=0;
    /* Six unrelated reports pending BEFORE the first detent. A fast follow-up
     * can arrive while the phone is still digesting that first report. */
    for(int c=0;c<30000;++c) {
        int dt=12+draw()%155;
        int latency=1+draw()%250;
        int service=1+draw()%42;
        preload_ms=1+draw()%160;
        if(c&1){group_ms=30+draw()%271;group_phase=draw()%group_ms;}
        else group_ms=0;
        feedback(dt,latency,service,1,0);
    }
    preload_ms=group_ms=0;
    fifo_checks();
    parser_checks();
    printf("errors=%d\n",errors);return !!errors;
}
