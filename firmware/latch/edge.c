// SPDX-License-Identifier: Apache-2.0
// Single-shot OW-LAT review firmware. All 16 instrument pins stay inputs.
#include "pico/stdlib.h"
#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/sync.h"
#include "hardware/pio.h"
#include "changes_program.h"
#include "edge.h"
#ifdef OW_WATCH
#include "watch.h"
#endif

static volatile uint32_t ring[EDGE_WORDS] __attribute__((aligned(1u<<EDGE_RING_BITS)));
static edge_log log_data;
#ifdef OW_TRACE
#include "trace.h"
static edge_trace history;
#endif

static void acquire(void) {
    PIO io=pio0;
    const unsigned sm=0;
    if (clock_get_hz(clk_sys)!=25u*EDGE_HZ) {log_data.state=E_TIME; return;}
    const struct pio_program program={.instructions=edge_code,.length=EDGE_WRAP+1,.origin=-1};
    unsigned offset=pio_add_program(io,&program);
    pio_sm_config cfg=pio_get_default_sm_config();
    sm_config_set_wrap(&cfg,offset+EDGE_WRAP_TARGET,offset+EDGE_WRAP);
    sm_config_set_in_pins(&cfg,2);
    sm_config_set_in_shift(&cfg,false,false,32);
    sm_config_set_clkdiv_int_frac(&cfg,1,0);
    sm_config_set_fifo_join(&cfg,PIO_FIFO_JOIN_RX);
    for (unsigned pin=2;pin<=17;pin++) {
        pio_gpio_init(io,pin);
        gpio_pull_down(pin);
    }
    pio_sm_set_consecutive_pindirs(io,sm,2,16,false);
    pio_sm_init(io,sm,offset,&cfg);
    uint32_t stall=1u<<(PIO_FDEBUG_RXSTALL_LSB+sm);
    io->fdebug=stall;
    int ch=dma_claim_unused_channel(true);
    dma_channel_config d=dma_channel_get_default_config(ch);
    channel_config_set_transfer_data_size(&d,DMA_SIZE_32);
    channel_config_set_dreq(&d,pio_get_dreq(io,sm,false));
    channel_config_set_read_increment(&d,false);
    channel_config_set_write_increment(&d,true);
    channel_config_set_ring(&d,true,EDGE_RING_BITS);
    dma_channel_hw_t *hw=dma_channel_hw_addr(ch);
    dma_channel_configure(ch,&d,ring,&io->rxf[sm],UINT32_MAX,true);
    uint64_t deadline=time_us_64()+60000000u;
    pio_sm_set_enabled(io,sm,true);
    uint32_t used=0;
#ifdef OW_WATCH
    edge_watch watch={0};
#endif
    while (log_data.state<E_DONE) {
        if (!healthy(&log_data,io->fdebug&stall,hw->ctrl_trig&DMA_CH0_CTRL_TRIG_AHB_ERROR_BITS,
                     time_us_64()>=deadline)) break;
#ifdef OW_WATCH
        if (!watch_progress(&watch,&log_data,time_us_64())) break;
#endif
        if (!pending(&log_data,UINT32_MAX-hw->transfer_count,used)) continue;
        __dmb();
        unsigned index=used&(EDGE_WORDS-1);
        uint32_t input=ring[index];
        uint32_t t=ring[index+1];
        __dmb();
        if (!pending(&log_data,UINT32_MAX-hw->transfer_count,used)) continue;
        used+=2;
        enum edge_state before=log_data.state;
#ifdef OW_TRACE
        trace_push(&history,input,t);
#endif
        edge_event(&log_data,input,t);
        if (before==E_READY && log_data.state==E_RUN) deadline=time_us_64()+41000000u;
    }
    pio_sm_set_enabled(io,sm,false);
    healthy(&log_data,io->fdebug&stall,hw->ctrl_trig&DMA_CH0_CTRL_TRIG_AHB_ERROR_BITS,false);
    dma_channel_abort(ch);
    dma_channel_unclaim(ch);
}

int main(void) {
    acquire();
    stdio_init_all();
    while (true) {
        int request=getchar();
#ifdef OW_TRACE
        if (request=='D') {
            trace_output(&history,&log_data);
            fflush(stdout);
        }
#endif
        if (request=='R') {
            edge_output(&log_data);
            fflush(stdout);
        }
    }
}
