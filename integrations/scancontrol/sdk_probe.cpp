// SPDX-License-Identifier: Apache-2.0
// Compile and link only. No device discovery, handles or data acquisition.
#include <arv.h>
#include <glib.h>
#ifdef CHECK_LLT
#include <llt.h>
#include <mescan.h>

// External linkage forces the linker to resolve the driver's conversion API.
// There is no invocation, even if somebody starts the probe by mistake.
int check_conversion(CInterfaceLLT &api, TScannerType type, guint8 *buffer,
                     unsigned short *intensity, unsigned short *threshold, double *x, double *z) {
    TPartialProfile profile{};
    profile.nStartPoint = 0;
    profile.nStartPointData = 0;
    profile.nPointDataWidth = 8;
    profile.nPointCount = 2048;
    return api.ConvertPartProfile2Values(buffer, 2048 * 8, &profile, type, 0,
                                         nullptr, intensity, threshold, x, z, nullptr, nullptr);
}
#endif
GType check_aravis_type() { return arv_camera_get_type(); }
int main() { return 0; }
