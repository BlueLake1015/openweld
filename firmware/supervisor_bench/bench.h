// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "wis_core.h"
#include "wis_analog.h"
#include <cstring>
#include <cstdio>

namespace bench {
constexpr unsigned samples=16;
inline wis::Inputs decode(uint32_t asserted, const uint32_t sums[3]) {
    wis::Inputs in;
    in.estop_ok=asserted & 1;
    in.key_live=asserted & 2;
    in.door_closed=asserted & 4;
    in.gas_ok=asserted & 8;
    in.fume_ok=asserted & 16;
    in.k1_released=asserted & 32;
    in.k2_released=asserted & 64;
    in.touch_raw=!(asserted & 128);
    in.trip_ok=in.motion_ok=true;  // this older test board has no such inputs
    wis::HallScale scale;
    scale.vnom_over_s_da=5000;     // 10 mV/A bench stimulus
    in.current_valid=wis::hall_current_da(sums[0],sums[1],samples,scale,&in.current_da);
    in.voltage_dv=wis::arc_voltage_dv(sums[2],samples);
    return in;
}

// This firmware only reports what the state machine would have requested.
// It has no write path to output pins, the motion controller or a welder.
class Shadow {
    wis::Core core;
    bool started=false;
    uint32_t previous=0, peak_gap=0, scans=0, invalid_current=0, changes=0, last_mask=0;
    wis::LineReader line;
public:
    Shadow() {
        char reply[wis::kMaxResp];
        core.handle_line("CFG welder_ready_ms 0",0,reply,sizeof reply);
    }
    void step(uint32_t now, uint32_t mask, const uint32_t adc[3]) {
        auto inputs=decode(mask,adc);
        if (started) {
            const uint32_t gap=now-previous; // unsigned wrap
            if (gap>peak_gap) peak_gap=gap;
            if (last_mask!=mask) ++changes;
        }
        ++scans;
        if (!inputs.current_valid) ++invalid_current;
        last_mask=mask;
        previous=now;
        started=true;
        core.step(now,inputs);
    }
    bool command(char byte,uint32_t now,char *reply,size_t size) {
        auto result=line.feed(byte);
        if (result==wis::LineReader::Result::NONE) return false;
        if (result!=wis::LineReader::Result::LINE || strncmp(line.line(),"SIM ",4)!=0) {
            snprintf(reply,size,"ERR SIM_ONLY");
            return true;
        }
        if (strcmp(line.line(),"SIM DIAG")==0) {
            int n=snprintf(reply,size,"DIAG %lu %lu %lu %lu",(unsigned long)scans,
                (unsigned long)peak_gap,(unsigned long)invalid_current,(unsigned long)changes);
            if (n<0 || static_cast<size_t>(n)>=size) snprintf(reply,size,"ERR SIZE");
            return true;
        }
        return core.handle_line(line.line()+4,now,reply,size);
    }
    bool event(char *msg,size_t size) {return core.pop_event(msg,size);}
    const wis::Core& state() const { return core; }
};
}
