// SPDX-License-Identifier: GPL-2.0-only
// Link real planner code with memory-backed pins. Nothing connects to a HAL session.
#include "axis.c"
#include "ow_offset.h"
#define Y 1
#define DT .001
struct station {double received, base, correction;};

int main(void) {
    double lead;
    struct station input[OW_N];
    if (scanf("%lf",&lead)!=1 || (lead!=30 && lead!=60)) return 2;
    for (unsigned i=0;i<OW_N;i++) {
        struct station *p=&input[i];
        if (scanf("%lf %lf %lf",&p->received,&p->base,&p->correction)!=3 ||
            !isfinite(p->received) || !isfinite(p->base) || !isfinite(p->correction) ||
            p->received < 0 || (i && p->received<=input[i-1].received)) return 2;
    }
    char extra;
    if (scanf(" %c",&extra)==1) return 2;
    axis_init_all();
    if (axis_init_hal_io(0)) return 2;
    axis_initialize_external_offsets();
    axis_set_ext_offset_vel_limit(Y,2.0);
    axis_set_ext_offset_acc_limit(Y,50.0);
    axis_set_max_pos_limit(Y,580);
    axis_set_min_pos_limit(Y,0);
    double p[9]={0}, *ptrs[9];
    for(int i=0;i<9;i++) ptrs[i]=p+i;
    axis_hal_t *y=&hal_data->axis[Y];
    *y->eoffset_enable=1;
    *y->eoffset_scale=OW_SCALE;
    ow_pass pass={0};
    unsigned sent=0;
    double max_err=0,sum=0,peak_speed=0,peak_acc=0,prev_vel=0;
    int samples=0;
    for (unsigned tick=0;tick<52000 && !pass.done;tick++) {
        double t=tick*DT;
        double x=fmin(237,143-lead+3*t);
        if (sent<OW_N && input[sent].received<=t) sent++;
        ow_input in={x,lead,sent?input[sent-1].correction:0,
                     axis_get_ext_offset_curr_pos(Y),sent,tick/20,1,1,0};
        ow_tick(&pass,in);
        if(pass.fault) {
            fprintf(stderr,"servo tick %u rejected, fault %d\n",tick,pass.fault);
            return 3;
        }
        *y->eoffset_counts=pass.counts;
        axis_plan_external_offsets(DT,true,true);
        // Model linear interpolation of the nominal trajectory, separate from offsets.
        double pos=fmax(0,x-143);
        unsigned i=(unsigned)fmin(OW_N-2,pos);
        double fraction=pos-i;
        p[Y]=input[i].base+fraction*(input[i+1].base-input[i].base);
        double ideal=p[Y]+input[i].correction+
                     fraction*(input[i+1].correction-input[i].correction);
        if(axis_update_coord_with_bound(ptrs,DT)) {
            fprintf(stderr,"LinuxCNC soft limit at tick %u\n",tick);
            return 4;
        }
        double vel=axis_array[Y].ext_offset_tp.curr_vel;
        peak_speed=fmax(peak_speed,fabs(vel));
        peak_acc=fmax(peak_acc,fabs(vel-prev_vel)/DT);
        prev_vel=vel;
        if(x>=143) {
            double e=p[Y]-ideal;
            max_err=fmax(max_err,fabs(e));
            sum+=e*e;
            samples++;
        }
    }
    if(!pass.done || !samples || pass.ack!=OW_N || max_err>.05) return 5;
    printf("{\"simulation_only\":true,\"lead_mm\":%.0f,\"stations\":%u,"
           "\"travel_samples\":%d,\"planner_rms_mm\":%.9g,\"peak_mm\":%.9g,"
           "\"peak_offset_speed_mm_s\":%.9g,\"peak_offset_accel_mm_s2\":%.9g}\n",
           lead,pass.ack,samples,sqrt(sum/samples),max_err,peak_speed,peak_acc);
    return 0;
}
