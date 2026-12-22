// SPDX-License-Identifier: Apache-2.0
// New PLC instance per replay. Synthetic feedback from the previous cycle's
// internal request. Standard input contains event ticks only, never wire bytes.
#include <stdio.h>
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"
TIME __CURRENT_TIME;
BOOL __DEBUG;

int main(void) {
    unsigned start, end, loss, job, big, fault;
    char extra;
    if (scanf("%u%u%u%u%u%u %c", &start,&end,&loss,&job,&big,&fault,&extra)!=6
        || start<100 || start>=end || end>5500 || !job || job>1000 || big>1 || fault>4)
        return 2;
    OW_PROCESS_data__ s={0};
    OW_PROCESS_init__(&s,0);
    s.BIGENDIAN.value=big;
    s.JOB.value=job;
    unsigned on_ticks=0, tail=0, prev=99;
    for (unsigned tick=0;tick<=end+220;tick++) {
        if (s.SIMSTART.value) {
            if (!s.SIMREADY.value || s.SIMJOB.value!=job) return 3;
            if (++on_ticks>=16) tail=13;
        } else {
            on_ticks=0;
            if (tail) --tail;
        }
        int active=tail>0;
        unsigned trigger=start+(end-start)/2;
        int bad=tick>=trigger;
        unsigned beat=(fault==3 && bad ? trigger : tick)/50%2;
        BYTE b[40]={0};
        b[0]=2|beat|(active?0x78:0);
        b[1]=1|(active?2:0);
        b[6]=7;
        if (active) {
            b[8+big]=0xd2; b[9-big]=4;
            b[10+big]=0xc8; b[11-big]=1;
        }
        for (int j=0;j<40;j++) s.RX.value.table[j].value=b[j];
        s.BEGINTRIAL.value=tick==start-26;
        s.FRESH.value=!(bad && fault==4);
        s.GASPROOF.value=!(bad && fault==1);
        s.FLOWPROOF.value=!(bad && fault==2);
        s.TRACKING.value=tick<loss;
        s.ENDPASS.value=tick>=end;
        OW_PROCESS_body__(&s);
        if (prev!=s.PHASE.value) {
            prev=s.PHASE.value;
            printf("%u,%u,%u,%u,%u\n",tick,prev,s.FAULT.value,s.SIMREADY.value,s.SIMSTART.value);
        }
        if (s.FAULT.value && (s.SIMSTART.value || s.SIMREADY.value)) return 4;
        if (prev==30 && (tick<start || tick>=end)) return 5;
    }
    return prev==50 || prev==90 ? 0 : 6;
}
