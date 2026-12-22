// SPDX-License-Identifier: Apache-2.0
// Compile just the patched conversion and callback methods with a test double.
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstring>
#include <limits>
#include <vector>
constexpr int GENERAL_FUNCTION_FAILED=-1, GENERAL_FUNCTION_OK=1;
struct Partial {
    int nPointCount=2048, nStartPoint=0, nStartPointData=0, nPointDataWidth=8;
};
struct Device {
    int status=1, filled=2046;
    int ConvertPartProfile2Values(unsigned char*,size_t,Partial*,int,int,void*,
                                  unsigned short*,unsigned short*,double *x,double *z,void*,void*) {
        for (int i=0;i<filled;i++) { x[i]=i; z[i]=85; }
        return status;
    }
};
namespace sensor_msgs {namespace msg {struct PointCloud2 {};}}
namespace pcl_conversions {void toPCL(int,int&) {}}
struct Cloud {
    struct Point { double x,z,intensity; };
    struct Header { int stamp; } header;
    std::vector<Point> points=std::vector<Point>(2048);
};
namespace pcl {
struct PointXYZI {};
template<typename T> void toROSMsg(Cloud&,sensor_msgs::msg::PointCloud2&) {}
}
struct Publisher {
    int count=0;
    void publish(sensor_msgs::msg::PointCloud2&) {++count;}
};
struct ScanControlDriver {
    int resolution=2048,device_type=0,lost_values=2;
    std::vector<unsigned char> profile_buffer=std::vector<unsigned char>(16384);
    std::vector<double> value_x=std::vector<double>(2048),value_z=value_x;
    std::vector<unsigned short> maximum_intensity=std::vector<unsigned short>(2048),threshold=maximum_intensity;
    Partial t_partial_profile_;
    Cloud* point_cloud_msg;
    Device* device_interface_ptr;
    Publisher* publisher;
    ScanControlDriver& get_parameter(const char*) {return *this;}
    int as_int(){return resolution;}
    ScanControlDriver* get_clock(){return this;}
    int now(){return 1;}
    int ProcessAndPublishProfile(const void*,size_t);
    int Profile2PointCloud();
};
#include "methods.inc"
int main() {
    Cloud cloud;
    Device mock;
    Publisher pub;
    ScanControlDriver s;
    s.device_interface_ptr=&mock; s.publisher=&pub; s.point_cloud_msg=&cloud;
    unsigned char buf[16384]={0};
    assert(s.ProcessAndPublishProfile(buf,16384)==1);
    assert(cloud.points[0].z==.085 && std::isinf(cloud.points[2046].z));
    assert(s.ProcessAndPublishProfile(nullptr,16384)==-1);
    assert(s.ProcessAndPublishProfile(buf,16383)==-1);
    mock.filled=2045;
    assert(s.ProcessAndPublishProfile(buf,16384)==-1);
    mock.filled=2046; mock.status=-1;
    assert(s.ProcessAndPublishProfile(buf,16384)==-1);
    mock.status=1; s.t_partial_profile_.nPointCount=1024;
    assert(s.ProcessAndPublishProfile(buf,16384)==-1);
    assert(pub.count==1);
}
