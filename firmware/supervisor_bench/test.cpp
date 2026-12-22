// SPDX-License-Identifier: Apache-2.0
#include "bench.h"
#include <cassert>
#include <string>
int main() {
    uint32_t zero[3]={1861*16,3722*16,0};
    uint32_t signal[3]={2233*16,3722*16,447*16};
    uint32_t missing[3]={0,0,0};
    for (unsigned i=0;i<256;i++){
        auto v=bench::decode(i,zero);
        assert(v.estop_ok==bool(i&1) && v.key_live==bool(i&2));
        assert(v.door_closed==bool(i&4) && v.gas_ok==bool(i&8));
        assert(v.fume_ok==bool(i&16) && v.k1_released==bool(i&32));
        assert(v.k2_released==bool(i&64) && v.touch_raw==!(i&128));
        assert(v.current_valid && v.current_da==0 && v.voltage_dv==0);
    }
    auto v=bench::decode(255,signal);
    assert(v.current_valid && v.current_da==500 && v.voltage_dv==120);
    assert(!bench::decode(255,missing).current_valid);
    bench::Shadow s;
    uint32_t now=0;
    auto cmd=[&](std::string line){
        char msg[wis::kMaxResp]={};
        for(auto c:line+"\n") if(s.command(c,now,msg,sizeof(msg)))return std::string(msg);
        return std::string();
    };
    s.step(now,255,zero);
    assert(cmd("ARM")=="ERR SIM_ONLY");
    assert(cmd("SIM ARM")=="OK ARM");
    assert(cmd("SIM TRIG 1")=="OK TRIG 1");
    assert(s.state().outputs().trigger);
    s.step(++now,255-32,signal);
    assert(s.state().arc_ok());
    s.step(++now,255-32-4,signal);
    assert(s.state().fault()==wis::Fault::DOOR && !s.state().outputs().trigger);
    s.step(++now,255,zero);
    assert(!s.state().outputs().trigger);
    assert(cmd("SIM DIAG")=="DIAG 4 1 0 3");
    assert(cmd("DIAG")=="ERR SIM_ONLY");
    bench::Shadow clock;
    clock.step(UINT32_MAX-1,0,zero);
    clock.step(2,0,missing);
    char reply[wis::kMaxResp]={};
    for(auto byte:std::string("SIM DIAG\n")) clock.command(byte,2,reply,sizeof(reply));
    assert(std::string(reply)=="DIAG 2 4 1 0");
    puts("256 input combinations, ADC vectors and simulated trigger/door latch passed");
}
