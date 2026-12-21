#include <stdio.h>
#define RTAPI_MSG_WARN 1
#define RTAPI_MSG_ERR 2
#define RTAPI_MSG_NONE 0
#define rtapi_print_msg(level,...) fprintf(stderr,__VA_ARGS__)
#define rtapi_get_msg_level() 0
#define rtapi_set_msg_level(value) ((void)(value))
