// SPDX-License-Identifier: GPL-2.0-only
// Interactive simulation. Every exposure is calculated from the current carriage,
// before the parent generates the corresponding synthetic point cloud.
#include "axis.c"
#include "ow_feedback.h"
#include <string.h>

#define Y 1
#define DT .001
#define PITCH .0025

static double encoder(double y) { return round(y/PITCH)*PITCH; }
static double interpolated(const double *base, double x) {
    double at=fmax(0,fmin(94,x-143));
    unsigned i=(unsigned)fmin(OW_N-2,at);
    return base[i]+(at-i)*(base[i+1]-base[i]);
}

int main(int argc, char **argv) {
    if (argc!=2) return 2;
    const char *fault=argv[1];
    unsigned lead;
    double base[OW_N];
    if (scanf("%u",&lead)!=1 || (lead!=30 && lead!=60)) return 2;
    for (unsigned i=0;i<OW_N;i++) {
        if (scanf("%lf",&base[i])!=1 || !ow_between(base[i],285,295) ||
            (i && fabs(base[i]-base[i-1])>.5)) return 2;
    }

    axis_init_all();
    if (axis_init_hal_io(0)) return 3;
    axis_initialize_external_offsets();
    axis_set_ext_offset_vel_limit(Y,2);
    axis_set_ext_offset_acc_limit(Y,50);
    axis_set_max_pos_limit(Y,580);
    axis_set_min_pos_limit(Y,0);
    double p[9]={0}, *ptrs[9];
    for (int j=0;j<9;j++) ptrs[j]=p+j;
    axis_hal_t *y=&hal_data->axis[Y];
    *y->eoffset_enable=1;
    *y->eoffset_scale=OW_SCALE;
    ow_supervised state={0};
    ow_pass *pass=&state.pass;
    unsigned trigger=0, sent=0, ready=0;
    double delta=0, pending=0, carriage=base[0], command=base[0], peak=0;
    // Inject at X=158 where Y is moving. All timestamps are virtual.
    const unsigned inject=1000*(lead+15)/3;
    unsigned encoder_seq=0;
    double frozen_x=0;
    int lost=0;
    for(unsigned tick=0;tick<52000;tick++) {
        double x=fmin(237,143.-lead+.003*tick);
        double ex=encoder(x);
        int hit=tick>=inject;
        if(tick==inject) frozen_x=ex;
        if(hit && !strcmp(fault,"x-stall")) ex=frozen_x;
        if(!hit || strcmp(fault,"stale")) encoder_seq++;
        if(!hit || strcmp(fault,"y-stall")) {
            // Simplified first order lag with a 10 ms time constant.
            carriage+=(command-carriage)*(1-exp(-DT/.010));
        }
        double ey=encoder(carriage);
        if(ready && tick==ready) {
            sent++;
            delta=pending;
            ready=0;
        }
        if(trigger<OW_N && tick==(trigger*1000+1)/3) {
            printf("capture %u %u %.8f %.8f %.8f %.8f\n",trigger,tick,ex,ey,x,carriage);
            fflush(stdout);
            unsigned response, delay;
            if(scanf("%u %u %lf",&response,&delay,&pending)!=3 ||
               response!=trigger || delay<1 || delay>100 || !isfinite(pending)) return 4;
            if(!hit || strcmp(fault,"profile-loss")) ready=tick+delay;
            else lost=1;
            trigger++;
        }
        ow_input input={ex,lead,delta,axis_get_ext_offset_curr_pos(Y),
            sent, tick/20,!lost,1,hit && !strcmp(fault,"limit")};
        ow_feedback fb={encoder_seq, 1, hit && !strcmp(fault,"external-stop"),
                        x,command,ex,ey};
        if(hit && !strcmp(fault,"no-encoder")) fb.valid=0;
        ow_supervise(&state,input,fb);
        if(pass->fault) {
            printf("stop %u %u %d %u %d\n",tick,inject,pass->fault,pass->ack,pass->counts);
            return 0;
        }
        peak=fmax(peak,fabs(ey-command));
        *y->eoffset_counts=pass->counts;
        axis_plan_external_offsets(DT,true,true);
        p[Y]=interpolated(base,x);
        if(axis_update_coord_with_bound(ptrs,DT)) return 5;
        command=p[Y];
        if (x>=143 && (tick%10==0 || pass->done))
            printf("trace %u %.8f %.8f %.8f %.8f %.8f %u\n",tick,x,ex,command,carriage,ey,pass->ack);
        if(pass->done) {
            printf("done %u %u %.9f\n",tick,pass->ack,peak);
            return 0;
        }
    }
    return 6;
}
