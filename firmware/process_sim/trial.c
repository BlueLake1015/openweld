// SPDX-License-Identifier: Apache-2.0
// Memory-only virtual peer. There are deliberately no transport or I/O calls.
#include <stdio.h>
#include <assert.h>
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"
TIME __CURRENT_TIME;
BOOL __DEBUG;

static void trial(int fault,int big) {
    OW_PROCESS_data__ s={0};
    OW_PROCESS_init__(&s,0);
    int wait=0,tail=0,travel=0,previous=-1;
    s.BIGENDIAN.value=big;
    s.JOB.value=42;
    for (int tick=0;tick<6500;tick++) {
        unsigned phase=s.PHASE.value;
        int hold=(phase==40 && (tail++<12 || fault==11));
        int active=(phase==20 && wait++>=15 && fault!=8) || phase==30 || hold;
        if (phase==30) travel++;
        if (fault==7 && tick==10) active=1;
        if (fault==12 && phase==50) active=1;
        if (fault==9 && travel==20) active=0;
        BYTE b[40]={0};
        b[0]=2 | ((fault==1)?0:((tick/50)%2)) | (active?0x78:0);
        b[1]=1 | (active?2:0);
        b[6]=7;
        if (fault==5 && travel==25) b[1]&=~1;
        if (active) {
            b[8+big]=0xd2; b[9-big]=4;
            b[10+big]=0xc8; b[11-big]=1;
        }
        for (int j=0;j<40;j++) s.RX.value.table[j].value=b[j];
        s.BEGINTRIAL.value=fault==-1 || tick==55;
        s.FRESH.value=!(fault==15 && travel==44);
        if (fault==14 && tick==54) s.BIGENDIAN.value=!big;
        s.GASPROOF.value=!(fault==2 && travel==15);
        s.FLOWPROOF.value=!(fault==16 && travel==44);
        s.TRACKING.value=!(fault==3 && travel==35);
        if (fault==4 && travel==40) s.JOB.value=43;
        s.ENDPASS.value=(fault==6 && tick==20) || (travel>=2900 && fault!=10);
        OW_PROCESS_body__(&s);
        assert(s.CURRENTTENTHS.value==(active?456:0));
        assert(s.VOLTAGEHUNDREDTHS.value==(active?1234:0));
        if (fault<0) { assert(!s.PHASE.value && !s.SIMSTART.value); continue; }
        if (s.PHASE.value!=previous) {
            previous=s.PHASE.value;
            printf("%d,%d,%d,%u,%u,%u,%u,%u,%u\n",fault,big,tick,s.PHASE.value,s.FAULT.value,
                   s.SIMREADY.value,s.SIMSTART.value,s.VOLTAGEHUNDREDTHS.value,s.CURRENTTENTHS.value);
        }
        if (s.FAULT.value) assert(!s.SIMREADY.value && !s.SIMSTART.value);
        if (s.SIMSTART.value) assert(s.SIMREADY.value && s.SIMJOB.value==42);
    }
    if (fault<0) return;
    assert(s.FAULT.value==(fault==15?1:fault==16?2:fault));
    assert(s.PHASE.value==(fault?90:50));
    assert(!s.SIMREADY.value && !s.SIMSTART.value);
}

int main(void) {
    puts("scenario,big_endian,tick_10ms,phase,fault,virtual_ready,virtual_start,centivolts,deciamps");
    for (int big=0;big<2;big++) {
        for (int fault=-1;fault<=12;fault++) trial(fault,big);
        for (int fault=14;fault<=16;fault++) trial(fault,big);
    }
}
