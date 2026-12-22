// SPDX-License-Identifier: GPL-2.0-only
// In-memory T30 simulation. Synchronous fixture records only. No driver or hardware.
#include "axis.c"
#include "ow_pair.h"
#include <string.h>

static double scale_reading(double mm) { return round(mm * 1000.) / 1000.; }

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    const char *test = argv[1];
    double base[OW_N][2];
    for (unsigned i=0; i<OW_N; i++) {
        if (scanf("%lf%lf", &base[i][0], &base[i][1])!=2) return 2;
        for (int j=0; j<2; j++) {
            double b=base[i][j];
            if (!ow_between(b,j?98:285,j?105:295) ||
                (i && fabs(b-base[i-1][j])>(j?.3:.5))) return 2;
        }
    }
    axis_init_all();
    if (axis_init_hal_io(0)) return 3;
    axis_initialize_external_offsets();
    for (int a=1; a<=2; a++) {
        axis_set_ext_offset_vel_limit(a,2);
        axis_set_ext_offset_acc_limit(a,50);
        axis_set_min_pos_limit(a,a==1?285:98);
        axis_set_max_pos_limit(a,a==1?295:130);
        *hal_data->axis[a].eoffset_enable=1;
        *hal_data->axis[a].eoffset_scale=OW_SCALE;
    }
    double position[3]={base[0][0],base[0][0],base[0][1]};
    double cmd[2]={base[0][0],base[0][1]}, xyz[9]={0}, *ptrs[9];
    const double tau[3]={8.,13.,10.};
    for(int a=0;a<9;a++) ptrs[a]=xyz+a;
    unsigned next=0,seq=0,ready=0,phase=0,plc=0;
    double pending[2]={0},offset[2]={0},peak=0;
    ow_pair state={0};
    for (unsigned tick=0;tick<52000;tick++) {
        double x=fmin(237,83.+.003*tick);
        for (int j=0;j<3;j++)
            position[j]+=(cmd[j==2]-position[j])*(1-exp(-1./tau[j]));
        double y1=scale_reading(position[0]),y2=scale_reading(position[1]),z=scale_reading(position[2]);
        peak=fmax(peak,fabs(y1-y2));
        if (ready && ready==tick) {
            seq++;
            offset[0]=pending[0]; offset[1]=pending[1];
            ready=0;
        }
        if (next<OW_N && tick==(next*1000+1)/3) {
            printf("S %u %u %.6f %.6f %.6f %.6f\n",next,tick,x,y1,y2,z);
            fflush(stdout);
            unsigned id,delay;
            if (scanf("%u%u%lf%lf",&id,&delay,pending,pending+1)!=4 || id!=next || delay>100) return 4;
            if (!delay) state.fault=40; // producer rejected a pair
            ready=tick+delay;
            if (next==74 && !strcmp(test,"drop")) ready=0;
            if (next==74 && !strcmp(test,"correction")) pending[1]=.9;
            next++;
        }
        int hit=tick==24100;
        unsigned beat=(!strcmp(test,"clock") && tick>=24000 ? 24000:tick)/20;
        ow_input sample={x,60,offset[0],axis_get_ext_offset_curr_pos(1),
                         seq,beat,1,1,hit && !strcmp(test,"limit")};
        ow_feedback fb={tick,1,0,x,cmd[0],scale_reading(x),y1};
        if (hit && !strcmp(test,"frame")) fb.frame_no--;
        if (hit && !strcmp(test,"alarm")) fb.valid=0;
        if (hit && !strcmp(test,"x")) fb.encoder_x+=.08;
        if (hit && !strcmp(test,"skew")) y2-=.08;
        if (hit && !strcmp(test,"z")) z+=.08;
        ow_pair_tick(&state,sample,fb,y2,cmd[1],z,offset[1],axis_get_ext_offset_curr_pos(2));
        if (tick%10==0 || state.fault) {
            printf("P %u %d %u %.6f %.6f %.6f %.6f\n",tick,state.fault,state.ack,x,y1,y2,z);
            fflush(stdout);
            if (scanf("%u%u",&phase,&plc)!=2) return 5;
            if (plc || state.fault) {
                if (!plc || phase!=90) return 6;
                printf("END %u %d %u %u %.6f\n",tick,state.fault,plc,state.ack,peak);
                return 0;
            }
            if ((tick>=21340 && tick<50000) != (phase==30)) return 7;
        }
        // Baseline came from the completed first scan. Only corrections arrive online.
        double u=fmax(0.,x-143.);
        int i=(int)fmin(OW_N-2,u);
        double t=u-i;
        for(int j=0;j<2;j++) {
            *hal_data->axis[j+1].eoffset_counts=j?state.z_out:state.y_out;
            xyz[j+1]=(1-t)*base[i][j]+t*base[i+1][j];
        }
        axis_plan_external_offsets(.001,true,true);
        if (axis_update_coord_with_bound(ptrs,.001)) return 8;
        cmd[0]=xyz[1]; cmd[1]=xyz[2];
        if (state.z.done) {
            if (phase!=50 || state.ack!=95) return 9;
            printf("END %u 0 0 %u %.6f\n",tick,state.ack,peak);
            return 0;
        }
    }
    return 10;
}
