// SPDX-License-Identifier: Apache-2.0
// Virtual test peer for one T30 pass. Process images never leave this process.
#include <stdio.h>
#include <string.h>
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"
TIME __CURRENT_TIME;
BOOL __DEBUG;

int main(int argc,char **argv) {
    unsigned job,big,expected=0,on=0,tail=0;
    if (argc!=2 || scanf("%u%u",&job,&big)!=2 || !job || job>1000 || big>1) return 2;
    OW_PROCESS_data__ s={0};
    OW_PROCESS_init__(&s,0);
    s.JOB.value=job;
    s.BIGENDIAN.value=big;
    BYTE tx[40]={0};
    const char *test=argv[1];
    int moving=!strncmp(test,"moving-",7);
    if (moving) test+=7;
    unsigned tick,valid,frozen=0;
    while(scanf("%u%u",&tick,&valid)==2) {
        if (tick!=expected++ || tick>5400 || valid>1) return 3;
        // Consume previous virtual job and request. No located PLC variables or network.
        unsigned selected=tx[8+big]+256u*tx[9-big];
        int ready=(tx[0]&2)!=0, request=tx[0]&1;
        if (request && (!ready || selected!=job || ((tx[0]>>2)&31)!=2)) return 4;
        if (request) {
            if (++on>=16) tail=13;
        } else {
            on=0;
            if (tail) --tail;
        }
        unsigned begin=tick==2108,end=tick>=5000,next=0,bad=tick>=2410;
        if (moving && (scanf("%u%u%u%u",&begin,&end,&next,&bad)!=4 ||
                       begin>1 || end>1 || next>1 || bad>1)) return 7;
        if (bad && !frozen) frozen=tick;
        int active=tail>0;
        BYTE b[40]={0};
        unsigned beat=(!strcmp(test,"heartbeat") && bad?frozen:tick)/50%2;
        b[0]=2|beat|(active?0x78:0); b[1]=1|(active?2:0); b[6]=7;
        if (active) {
            b[8+big]=0xd2; b[9-big]=4; b[10+big]=0xc8; b[11-big]=1;
        }
        if (bad && !strcmp(test,"voltage")) b[8]=b[9]=0;
        if (bad && !strcmp(test,"process")) b[6]=1;
        for (int j=0;j<40;j++) s.RX.value.table[j].value=b[j];
        s.BEGINTRIAL.value=begin;
        s.NEXTSECTION.value=next;
        s.FRESH.value=!(bad && !strcmp(test,"link"));
        s.GASPROOF.value=!(bad && !strcmp(test,"gas"));
        s.FLOWPROOF.value=!(bad && !strcmp(test,"coolant"));
        s.TRACKING.value=valid;
        s.ENDPASS.value=end;
        if (bad && !strcmp(test,"job")) s.JOB.value=job==1000?1:job+1;
        OW_PROCESS_body__(&s);
        memset(tx,0,sizeof(tx));
        if (s.SIMREADY.value) {
            tx[0]=(2<<2)|2|s.SIMSTART.value;
            tx[8+big]=s.SIMJOB.value&255;
            tx[9-big]=s.SIMJOB.value>>8;
        }
        if (s.FAULT.value && (tx[0] || s.SIMREADY.value || s.SIMSTART.value)) return 5;
        printf("%u %u %u %u %u %u\n",s.PHASE.value,s.FAULT.value,s.SIMREADY.value,s.SIMSTART.value,
               s.VOLTAGEHUNDREDTHS.value,s.CURRENTTENTHS.value);
        fflush(stdout);
    }
    return (s.PHASE.value==90 || s.PHASE.value==50)?0:6;
}
