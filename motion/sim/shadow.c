// SPDX-License-Identifier: GPL-2.0-only
// Causal two-axis stream consumer. Only in-memory LinuxCNC planner pins.
#include "axis.c"
#include "ow_pair.h"
#include <string.h>

static double measured(double v) { return round(v*1000)/1000; }

int main(int argc, char **argv) {
    unsigned lead;
    if (argc!=2 || scanf("%u",&lead)!=1 || (lead!=30 && lead!=60)) return 2;
    const char *fault=argv[1];
    axis_init_all();
    if (axis_init_hal_io(0)) return 3;
    axis_initialize_external_offsets();
    for (int a=1;a<=2;a++) {
        axis_set_ext_offset_vel_limit(a,2);
        axis_set_ext_offset_acc_limit(a,50);
        axis_set_min_pos_limit(a,0);
        axis_set_max_pos_limit(a,a==1?580:245);
        *hal_data->axis[a].eoffset_enable=1;
        *hal_data->axis[a].eoffset_scale=OW_SCALE;
    }
    ow_pair state={0};
    double xyz[9]={0}, *ptrs[9];
    for(int a=0;a<9;a++) ptrs[a]=xyz+a;
    unsigned next=0, seq=0, ready=0;
    double pending[2], offset[2]={0}, peak[2]={0};
    // A flat nominal path isolates external corrections. Model 10 ms lag.
    double cmd[2]={290,100}, position[2]={290,100};
    for (unsigned tick=0;tick<52000;tick++) {
        double x=fmin(237,143.-lead+.003*tick);
        for(int k=0;k<2;k++) position[k]+=(cmd[k]-position[k])*(1-exp(-.1));
        if (ready && ready==tick) {
            seq++;
            for(int k=0;k<2;k++) offset[k]=pending[k];
            ready=0;
        }
        if (next<OW_N && tick==(next*1000+1)/3) {
            if (!strcmp(fault,"pose")) {
                printf("%u %.6f %.6f\n",next,measured(position[0]),measured(position[1]));
                fflush(stdout);
            }
            unsigned index,delay;
            if (scanf("%u %u %lf %lf",&index,&delay,pending,pending+1)!=4 ||
                index!=next || delay<1 || delay>100) return 4;
            ready=tick+delay;
            if (index==45 && !strcmp(fault,"loss")) ready=0;
            if (index==45 && !strcmp(fault,"jump")) pending[1]=.9;
            next++;
        }
        int hit=tick==(lead+15)*1000/3;
        ow_input sample={measured(x),lead,offset[0],axis_get_ext_offset_curr_pos(1),
                         seq,tick/20,1,1,hit && !strcmp(fault,"limit")};
        ow_feedback fb={tick,1,0,x,cmd[0],measured(x),measured(position[0])};
        double y2=fb.encoder_y, z=measured(position[1]);
        if (hit && !strcmp(fault,"skew")) y2+=.08;
        if (hit && !strcmp(fault,"vertical")) z-=.08;
        if (hit && !strcmp(fault,"stale")) fb.frame_no--;
        ow_pair_tick(&state,sample,fb,y2,cmd[1],z,offset[1],axis_get_ext_offset_curr_pos(2));
        if (state.fault) break;
        *hal_data->axis[1].eoffset_counts=state.y_out;
        *hal_data->axis[2].eoffset_counts=state.z_out;
        axis_plan_external_offsets(.001,true,true);
        xyz[1]=290;
        xyz[2]=100;
        if (axis_update_coord_with_bound(ptrs,.001)) return 5;
        for(int k=0;k<2;k++) {
            cmd[k]=xyz[k+1];
            double d=(k?state.z_out:state.y_out)*OW_SCALE;
            peak[k]=fmax(peak[k],fabs(position[k]-(k?100:290)-d));
        }
        if (state.z.done) break;
    }
    if (!state.fault && (!state.z.done || state.ack!=OW_N)) return 6;
    printf("{\"simulation_only\":true,\"fault\":%d,\"ack\":%u,\"finished\":%s,"
           "\"last_counts\":[%d,%d],\"peak_lag_mm\":[%.9g,%.9g]}\n",
           state.fault,state.ack,state.z.done && !state.fault?"true":"false",
           state.y_out,state.z_out,peak[0],peak[1]);
    return 0;
}
