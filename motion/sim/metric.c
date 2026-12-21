// SPDX-License-Identifier: GPL-2.0-only
// Dry two-axis offset replay using LinuxCNC planners and memory-backed pins only.
#include "axis.c"
#include "ow_offset.h"

#define DT .001
typedef struct { double base[2], offset[2]; } target;

int main(void) {
    unsigned count;
    target path[OW_N] = {0};
    const double center[2]={290,100}, range[2]={1.25,.75}, slew[2]={.25,.15};
    if (scanf("%u",&count)!=1 || count<5 || count>91) return 2;
    for (unsigned i=1;i<=count;i++) {
        for (int k=0;k<2;k++) {
            double b,t;
            if (scanf("%lf%lf",&b,&t)!=2 || !ow_between(b,center[k]-5,center[k]+5)
                || !ow_between(t,center[k]-5,center[k]+5) || fabs(t-b)>range[k]+1e-8
                || fabs(t-b-path[i-1].offset[k])>slew[k]+1e-8) return 2;
            if (i>1 && (fabs(b-path[i-1].base[k])>2*slew[k]+1e-8 ||
                fabs(t-path[i-1].base[k]-path[i-1].offset[k])>2*slew[k]+1e-8)) return 2;
            path[i].base[k]=b;
            path[i].offset[k]=t-b;
        }
    }
    char extra;
    if (scanf(" %c",&extra)==1) return 2;
    // One mm run-in with the nominal position held while corrections ramp up.
    path[0].base[0]=path[1].base[0];
    path[0].base[1]=path[1].base[1];
    axis_init_all();
    if (axis_init_hal_io(0)) return 3;
    axis_initialize_external_offsets();
    for (int a=1;a<=2;a++) {
        axis_set_ext_offset_vel_limit(a,2.0);
        axis_set_ext_offset_acc_limit(a,50.0);
        axis_set_min_pos_limit(a,0);
        axis_set_max_pos_limit(a,a==1?580:245);
        *hal_data->axis[a].eoffset_enable=1;
        *hal_data->axis[a].eoffset_scale=OW_SCALE;
    }
    double position[9]={0}, *ptrs[9], ideal[2], peak[2]={0}, sum[2]={0};
    for(int a=0;a<9;a++) ptrs[a]=position+a;
    unsigned samples=0;
    for (unsigned tick=0;;tick++) {
        double u=fmin(count,tick*DT*3);
        unsigned i=(unsigned)fmin(count-1,u);
        double t=u-i;
        double w=t*t*(3-2*t);
        for (int k=0;k<2;k++) {
            double base=(1-w)*path[i].base[k]+w*path[i+1].base[k];
            double d=(1-w)*path[i].offset[k]+w*path[i+1].offset[k];
            position[k+1]=base;
            ideal[k]=base+d;
            *hal_data->axis[k+1].eoffset_counts=(int)lround(d/OW_SCALE);
        }
        axis_plan_external_offsets(DT,true,true);
        if (axis_update_coord_with_bound(ptrs,DT)) return 4;
        if (u>=1) {
            samples++;
            for(int k=0;k<2;k++) {
                double error=position[k+1]-ideal[k];
                if (!ow_between(error,-.05,.05)) return 5;
                peak[k]=fmax(peak[k],fabs(error));
                sum[k]+=error*error;
            }
        }
        if(u>=count) break;
    }
    printf("{\"simulation_only\":true,\"samples\":%u,\"rms_yz_mm\":[%.9g,%.9g],"
           "\"peak_yz_mm\":[%.9g,%.9g]}\n",samples,sqrt(sum[0]/samples),sqrt(sum[1]/samples),peak[0],peak[1]);
    return 0;
}
