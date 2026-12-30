// SPDX-License-Identifier: GPL-2.0-only
// Simulated X, dual-Y, Z gantry at 1 kHz. Text commands on stdin, no hardware.
// Straight segments use LinuxCNC's simple_tp along the path. Corrections pass
// through LinuxCNC's external offset planner (axis.c), as on the machine.
//
//   INIT x y z xmin xmax ymin ymax zmin zmax yspeed yaccel zspeed zaccel (corrections)
//   PATH n speed accel  then n lines "x y z"    first point = current nominal
//   SEAM first_x end_x max_y max_z slope spacing guard lag host_ticks
//   KNOT seq x dy dz final      BEAT      RELEASE      STOP      CLEAR
//   FAIL none|x|y|z|skew        STEP n -> "S tick x y1 y2 z nx ny nz ..."
#include "axis.c"
#include "ow_seam.h"
#include <string.h>
#define SCALE 0.0025
#define MAX_POINTS 6000

enum { F_LIMIT = 50, F_X, F_Y, F_Z, F_SKEW };
static double pts[MAX_POINTS][3], along[MAX_POINTS];
static double micron(double v) { return round(v * 1000) / 1000; }

int main(void) {
    static ows_seam seam;
    simple_tp_t tp = {0};
    double nom[3] = {0}, cmd[9] = {0}, *ptrs[9], pos[4], prev[3];
    const double tau[4] = {8, 13, 14, 10}; // ms, X Y1 Y2 Z
    char word[16], fail[8] = "none";
    int n = 0, seg = 0, fault = 0, ready = 0;
    unsigned tick = 0, beat = 0;
    double off[4] = {0};
    for (int i = 0; i < 9; i++) ptrs[i] = cmd + i;
    while (scanf("%15s", word) == 1) {
        if (!strcmp(word, "INIT")) {
            double l[6];
            if (ready || scanf("%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf", nom, nom + 1, nom + 2, l, l + 1,
                               l + 2, l + 3, l + 4, l + 5, off, off + 1, off + 2, off + 3) != 13) return 2;
            axis_init_all();
            if (axis_init_hal_io(0)) return 2;
            axis_initialize_external_offsets();
            for (int a = 0; a < 3; a++) {
                if (!ows_in(nom[a], l[2 * a], l[2 * a + 1])) return 2;
                axis_set_min_pos_limit(a, l[2 * a]);
                axis_set_max_pos_limit(a, l[2 * a + 1]);
            }
            for (int a = 1; a < 3; a++) {
                axis_set_ext_offset_vel_limit(a, off[2 * a - 2]);
                axis_set_ext_offset_acc_limit(a, off[2 * a - 1]);
                *hal_data->axis[a].eoffset_enable = 1;
                *hal_data->axis[a].eoffset_scale = SCALE;
            }
            pos[0] = nom[0]; pos[1] = pos[2] = nom[1]; pos[3] = nom[2];
            for (int a = 0; a < 3; a++) prev[a] = nom[a];
            ready = 1;
        } else if (!ready) {
            return 3;
        } else if (!strcmp(word, "PATH")) {
            double v, a;
            if (scanf("%d%lf%lf", &n, &v, &a) != 3 || n < 2 || n > MAX_POINTS || !(v > 0) || !(a > 0)) return 4;
            for (int i = 0; i < n; i++) {
                if (scanf("%lf%lf%lf", pts[i], pts[i] + 1, pts[i] + 2) != 3) return 4;
                along[i] = i ? along[i - 1] + sqrt(pow(pts[i][0] - pts[i - 1][0], 2) +
                                                   pow(pts[i][1] - pts[i - 1][1], 2) +
                                                   pow(pts[i][2] - pts[i - 1][2], 2)) : 0;
            }
            for (int a2 = 0; a2 < 3; a2++) if (!ows_in(pts[0][a2] - nom[a2], -0.002, 0.002)) return 5;
            if (tp.active || fault || seam.fault) return 6;
            tp.curr_pos = tp.curr_vel = 0;
            tp.pos_cmd = along[n - 1];
            tp.max_vel = v; tp.max_acc = a;
            tp.enable = 1;
            tp.active = along[n - 1] > 0;
            seg = 0;
        } else if (!strcmp(word, "SEAM")) {
            ows_limits l; double a, b;
            if (scanf("%lf%lf%lf%lf%lf%lf%lf%lf%u", &a, &b, &l.max_y, &l.max_z, &l.max_slope,
                      &l.max_spacing, &l.guard, &l.max_lag, &l.host_ticks) != 9) return 7;
            if (ows_start(&seam, l, a, b)) return 7;
        } else if (!strcmp(word, "KNOT")) {
            unsigned q; ows_knot k; int f;
            if (scanf("%u%lf%lf%lf%d", &q, &k.x, &k.y, &k.z, &f) != 5) return 8;
            ows_push(&seam, q, k, f, micron(pos[0]));
        } else if (!strcmp(word, "BEAT")) {
            beat++;
        } else if (!strcmp(word, "RELEASE")) {
            memset(&seam, 0, sizeof seam);
        } else if (!strcmp(word, "STOP")) {
            tp.enable = 0;
        } else if (!strcmp(word, "CLEAR")) {
            // Hold the correction but stop judging it, so the torch can be lifted.
            if (!tp.active) { double y = seam.y, z = seam.z; memset(&seam, 0, sizeof seam); seam.y = y; seam.z = z; }
        } else if (!strcmp(word, "FAIL")) {
            if (scanf("%7s", fail) != 1) return 9;
        } else if (!strcmp(word, "STEP")) {
            int count;
            if (scanf("%d", &count) != 1 || count < 1 || count > 1000) return 10;
            double oy = 0, oz = 0;
            while (count--) {
                tick++;
                if (tp.active || !tp.enable) simple_tp_update(&tp, 0.001);
                if (n) {
                    while (seg < n - 2 && tp.curr_pos >= along[seg + 1]) seg++;
                    double len = along[seg + 1] - along[seg];
                    double t = len > 0 ? fmin(1, fmax(0, (tp.curr_pos - along[seg]) / len)) : 1;
                    if (!tp.active && tp.enable) t = 1;
                    for (int a = 0; a < 3; a++) nom[a] = pts[seg][a] + t * (pts[seg + 1][a] - pts[seg][a]);
                }
                oy = axis_get_ext_offset_curr_pos(1);
                oz = axis_get_ext_offset_curr_pos(2);
                ows_tick(&seam, micron(pos[0]), oy, oz, beat);
                *hal_data->axis[1].eoffset_counts = (int)lround(seam.y / SCALE);
                *hal_data->axis[2].eoffset_counts = (int)lround(seam.z / SCALE);
                for (int a = 0; a < 3; a++) cmd[a] = nom[a];
                axis_plan_external_offsets(0.001, true, true);
                if (axis_update_coord_with_bound(ptrs, 0.001) && !fault) fault = F_LIMIT;
                const double want[4] = {cmd[0], cmd[1], cmd[1], cmd[2]};
                for (int j = 0; j < 4; j++) {
                    int axis = j < 2 ? j : j - 1;
                    int stuck = (fail[0] == 'x' && axis == 0) || (fail[0] == 'y' && axis == 1) ||
                                (fail[0] == 'z' && axis == 2) || (!strcmp(fail, "skew") && j == 2);
                    if (!stuck) pos[j] += (want[j] - pos[j]) * (1 - exp(-1 / tau[j]));
                    // LinuxCNC style following error: a floor plus a share of speed.
                    double v = fabs(cmd[axis] - prev[axis]) * 1000, limit = 0.2 + 0.02 * v;
                    if (!fault && fabs(pos[j] - want[j]) > limit) fault = F_X + axis;
                }
                if (!fault && fabs(pos[1] - pos[2]) > 0.2) fault = F_SKEW;
                for (int a = 0; a < 3; a++) prev[a] = cmd[a];
                if (fault || seam.fault) tp.enable = 0;
            }
            printf("S %u %.3f %.3f %.3f %.3f %.6f %.6f %.6f %d %d %u %d %.5f %.5f %.5f %.5f\n", tick,
                   micron(pos[0]), micron(pos[1]), micron(pos[2]), micron(pos[3]), nom[0], nom[1], nom[2],
                   tp.active != 0, fault ? fault : seam.fault, seam.next, seam.done, seam.y, seam.z, oy, oz);
            fflush(stdout);
        } else {
            return 11;
        }
    }
    return 0;
}
