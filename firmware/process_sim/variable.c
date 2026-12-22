// SPDX-License-Identifier: Apache-2.0
// Accelerated T30 replay. No device I/O, network, real-time clock or actuator.
#include <stdio.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"
TIME __CURRENT_TIME;
BOOL __DEBUG;

typedef struct {
    unsigned capture, ready, present;
    double y,z;
} profile;
static profile rows[95];

static unsigned cycle(OW_PROCESS_data__ *s, unsigned clock, int begin, int end,
                      int valid, int gas, int fresh, int big, int active, unsigned job) {
    BYTE b[40]={0};
    b[0]=2|((clock/50)%2)|(active?0x78:0);
    b[1]=1|(active?2:0);
    b[6]=7;
    if (active) {
        b[8+big]=0xd2; b[9-big]=4;
        b[10+big]=0xc8; b[11-big]=1;
    }
    for (int j=0;j<40;j++) s->RX.value.table[j].value=b[j];
    s->JOB.value=job;
    s->BIGENDIAN.value=big;
    s->BEGINTRIAL.value=begin;
    s->ENDPASS.value=end;
    s->FRESH.value=fresh;
    s->GASPROOF.value=gas;
    s->FLOWPROOF.value=1;
    s->TRACKING.value=valid;
    OW_PROCESS_body__(s);
    if ((s->FAULT.value && (s->SIMSTART.value || s->SIMREADY.value)) ||
        (s->SIMSTART.value && s->SIMJOB.value!=job)) exit(8);
    return s->PHASE.value;
}

static double quant(double x) { return round(1000*x)/1000.; }
int main(int argc,char **argv) {
    if (argc!=2) return 2;
    const char *test=argv[1];
    unsigned job,big,loops,start[2],stop[2];
    if (scanf("%u%u%u%u%u%u%u",&job,&big,&loops,start,stop,start+1,stop+1)!=7 ||
        !job || job>1000 || big>1 || !loops || loops>3000) return 2;
    for (unsigned j=0;j<2;j++)
        if (start[j]<100 || start[j]>=stop[j] || stop[j]>5500 ||
            (j && start[j]<stop[j-1]+150)) return 2;
    for (unsigned i=0;i<95;i++) {
        profile *r=rows+i;
        if (scanf("%u%u%u%lf%lf",&r->capture,&r->ready,&r->present,&r->y,&r->z)!=5 ||
            r->capture>40000 || r->ready<r->capture || r->ready-r->capture>100 ||
            r->present!=((i>=4 && i<=42)||(i>=50 && i<=90)) ||
            !(r->y>=285 && r->y<=295 && r->z>=98 && r->z<=105)) return 3;
    }
    unsigned clock=0,scans=0,segments=0;
    // Separate idle peer remains live across every virtual re-index and section reset.
    OW_PROCESS_data__ standby={0};
    OW_PROCESS_init__(&standby,0);
    double peak=0,skew=0;
    int persistent=!strcmp(test,"continuous");
    OW_PROCESS_data__ s={0};
    OW_PROCESS_init__(&s,0);
    for (unsigned loop=0;loop<loops;loop++) {
        // The simulated fixture is re-indexed between runs. No return stroke here.
        double x=83,y1=290,y2=290,z=100;
        unsigned next=0,ack=0,phase=0,section=0,on=0,tail=0;
        if (!persistent && loop) {
            memset(&s,0,sizeof(s)); OW_PROCESS_init__(&s,0);
        }
        if (persistent && loop && s.PHASE.value!=50) return 13;
        for (unsigned i=0;i<60000;i++,clock++) {
            double t=i*.001;
            double v=3.25+1.10*sin(t*.8)+.35*cos(t*2.7);
            if (next<95 && x>=83+next) {
                if (rows[next].capture!=i) return 4;
                next++;
            }
            if (ack<next && i>=rows[ack].ready && !(ack==74 && !strcmp(test,"drop"))) ack++;
            int valid=!(ack<next && i>rows[ack].capture+100);
            int k=floor(x-143.);
            double u=x-143.-k;
            // Flat margins and the gap interpolate in virtual space with the request off.
            int a=k<4?4:k>90?90:k>42 && k<50?42:k;
            int b=a==42?50:a==90?90:a+1;
            if (a==42) u=(x-185.)/8;
            if (k<4 || k>=90) u=0;
            double yy=290,zz=100;
            if (ack>(unsigned)b) {
                double blend=fmin(1.,fmax(0.,(x-95.)/30.));
                yy+=blend*(rows[a].y+u*(rows[b].y-rows[a].y)-yy);
                zz+=blend*(rows[a].z+u*(rows[b].z-rows[a].z)-zz);
            } else if (x>=144) valid=0;
            y1+=(yy-y1)*.1175031;
            y2+=(yy-y2)*.07403892;
            z+=(zz-z)*.09516258;
            int injected=i>=10*(start[section]+100) && section==big;
            double left=quant(y1),right=quant(y2)+(injected && !strcmp(test,"skew")?.1:0);
            if (fabs(left-right)>.05) valid=0;
            skew=fmax(skew,fabs(left-right));
            if (clock%10==0 && cycle(&standby,clock/10,0,0,1,1,1,big,0,job)!=0) return 11;
            if (i%10==0) {
                unsigned c=i/10;
                s.NEXTSECTION.value=persistent && loop && c==0;
                if (phase==50 && !section && c>=stop[0]+50) {
                    segments++; section=1;
                    if (persistent) s.NEXTSECTION.value=1;
                    else { memset(&s,0,sizeof(s)); OW_PROCESS_init__(&s,0); }
                }
                if (s.SIMSTART.value) {
                    if (++on>=16) tail=13;
                } else {
                    on=0; if (tail) --tail;
                }
                phase=cycle(&s,persistent?scans:clock/10,c==start[section]-26,c>=stop[section],valid,
                        !(injected && !strcmp(test,"gas")),!(injected && !strcmp(test,"link")),
                        big,tail>0,job);
                scans++;
                if (phase==90) {
                    unsigned fault=s.FAULT.value;
                    // Reasserting begin after the fault must leave the failed instance latched.
                    for (int j=1;j<=100;j++)
                        if (cycle(&s,clock/10+j,1,0,1,1,1,big,0,job)!=90 || s.FAULT.value!=fault) return 5;
                    printf("FAULT %u %u %u\n",i,fault,ack);
                    return 0;
                }
                if ((phase==30)!=(c>=start[section] && c<stop[section])) return 6;
            }
            if (phase==30) {
                if (ack<=(unsigned)b || fabs(left-yy)>.05 || fabs(right-yy)>.05 || fabs(quant(z)-zz)>.05) return 7;
                peak=fmax(peak,fmax(fabs((left+right)*.5-yy),fabs(quant(z)-zz)));
            }
            if (!loop && i%50==0)
                printf("P %u %.5f %.3f %.3f %.3f %u %u %.4f\n",i,x,left,right,quant(z),ack,phase,v);
            if (x>=237) {
                if (!section || phase!=50 || ack!=95 || s.SIMREADY.value || s.SIMSTART.value) return 9;
                segments++; clock++; break;
            }
            x=fmin(237,x+.001*v);
        }
        if (segments!=2*(loop+1)) return 10;
    }
    if (cycle(&standby,clock/10,0,0,1,1,0,big,0,job)!=90 || standby.FAULT.value!=1) return 12;
    if (persistent) {
        s.NEXTSECTION.value=0;
        if (cycle(&s,scans,0,0,1,1,0,big,0,job)!=90 || s.FAULT.value!=1) return 14;
        for (int j=1;j<=100;j++)
            if (cycle(&s,scans+j,1,0,1,1,1,big,0,job)!=90 || s.FAULT.value!=1) return 15;
    }
    printf("END %u %u %u %.6f %.6f\n",clock,scans,segments,peak,skew);
    return 0;
}
