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
    in.current_valid=wis::hall_current_da(sums[0],sums[1],samples,wis::HallScale{},&in.current_da);
    in.voltage_dv=wis::arc_voltage_dv(sums[2],samples);
    return in;
}

// This firmware only reports what the state machine would have requested.
// It has no write path to output pins, the motion controller or a welder.
class Shadow {
    wis::Core core;
    wis::LineReader line;
public:
    void step(uint32_t now, uint32_t mask, const uint32_t adc[3]) {
        core.step(now,decode(mask,adc));
    }
    bool command(char byte,uint32_t now,char *reply,size_t size) {
        auto result=line.feed(byte);
        if (result==wis::LineReader::Result::NONE) return false;
        if (result!=wis::LineReader::Result::LINE || strncmp(line.line(),"SIM ",4)!=0) {
            snprintf(reply,size,"ERR SIM_ONLY");
            return true;
        }
        return core.handle_line(line.line()+4,now,reply,size);
    }
    bool event(char *msg,size_t size) {return core.pop_event(msg,size);}
    const wis::Core& state() const { return core; }
};
}
