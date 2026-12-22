// SPDX-License-Identifier: GPL-2.0-only
// One stdin record per virtual millisecond. LinuxCNC external offsets on memory-only pins.
#include "axis.c"
#include "ow_offset.h"

int main(void) {
    axis_init_all();
    if (axis_init_hal_io(0)) return 2;
    axis_initialize_external_offsets();
    for (int j=1; j<=2; ++j) {
        axis_set_ext_offset_vel_limit(j,2.);
        axis_set_ext_offset_acc_limit(j,50.);
        axis_set_min_pos_limit(j,j==1 ? 285 : 98);
        axis_set_max_pos_limit(j,j==1 ? 295 : 130);
        *hal_data->axis[j].eoffset_enable=1;
        *hal_data->axis[j].eoffset_scale=OW_SCALE;
    }
    double position[9]={0}, *ptrs[9], goal[2];
    for (int i=0;i<9;i++) ptrs[i]=position+i;
    unsigned expected=0,t;
    int fields;
    while ((fields=scanf("%u%lf%lf%lf%lf",&t,position+1,position+2,goal,goal+1))!=EOF) {
        if (fields!=5 || t!=expected++ || t>=60000) return 3;
        for(int j=0;j<2;j++) {
            double lo=j?98:285,hi=j?130:295;
            double offset=goal[j]-position[j+1];
            if (!ow_between(position[j+1],lo,hi) || !ow_between(goal[j],lo,hi)
                || !ow_between(offset,j?-.75:-1.25,j?.75:1.25)) return 4;
            *hal_data->axis[j+1].eoffset_counts=(int)lround(offset/OW_SCALE);
        }
        axis_plan_external_offsets(.001,true,true);
        if (axis_update_coord_with_bound(ptrs,.001)) return 5;
        printf("%u %.9f %.9f\n",t,position[1],position[2]);
        fflush(stdout);
    }
    return expected?0:6;
}
