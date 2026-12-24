// SPDX-License-Identifier: Apache-2.0
// Host simulator for the exact assembled program, with an ideal FIFO and DMA.
// The timing model excludes electrical behavior, asynchronous input skew and CPU jitter.
#include "trace.h"
#include "changes_program.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    uint32_t reg[8], pc, cycles, samples, consumed, produced;
    uint32_t ram[EDGE_WORDS];
    edge_log log;
    edge_trace history;
} bench;

static void drain(bench *v) {
    while (v->log.state<E_DONE && pending(&v->log,v->produced,v->consumed)) {
        uint32_t k=v->consumed&(EDGE_WORDS-1);
        uint32_t value=v->ram[k], stamp=v->ram[k+1];
        assert(pending(&v->log,v->produced,v->consumed));
        v->consumed+=2;
        trace_push(&v->history,value,stamp);
        edge_event(&v->log,value,stamp);
    }
}

// Decode only the needed RP2040 PIO instructions. Fail on any unmodeled opcode.
static void execute(bench *v, uint16_t pins) {
    uint16_t op=edge_code[v->pc];
    v->pc=v->pc==EDGE_WRAP?EDGE_WRAP_TARGET:v->pc+1;
    unsigned src=op&7, dst=(op>>5)&7;
    uint32_t *r=v->reg;
    switch (op>>13) {
        case 0: {
            bool take=false;
            switch (dst) {
                case 0: take=true; break;
                case 4: take=(r[2]--!=0); break;
                case 5: take=r[1]!=r[2]; break;
                default: abort();
            }
            if (take) v->pc=op&31;
            break;
        }
        case 2:
            assert((op&255)==16 && v->cycles==3+25*v->samples);
            r[6]=(r[6]<<16)|pins;
            break;
        case 4:
            assert((op&255)==32);
            v->ram[v->produced++&(EDGE_WORDS-1)]=r[6];
            r[6]=0;
            break;
        case 5:
            assert((op&16)==0 && (src==2 || src==3 || src==6 || src==7));
            assert(dst==1 || dst==2 || dst==6 || dst==7);
            r[dst]=(op&8)?~r[src]:r[src];
            break;
        default: abort();
    }
    v->cycles+=1+((op>>8)&31);
    assert(v->pc<=EDGE_WRAP);
}

static void sample(bench *v, unsigned tick, uint16_t pins, bool service) {
    if (!v->samples) {
        assert(tick==0);
        execute(v,0);
        execute(v,0);
    }
    assert(tick>=v->samples && v->pc==EDGE_WRAP_TARGET);
    // Fast forward only through repetitions of the verified no-change branch.
    if (tick>v->samples) {
        uint32_t idle=tick-v->samples;
        v->reg[7]-=idle;
        v->cycles+=idle*25;
        v->samples=tick;
    }
    unsigned before=v->produced;
    bool changed=v->reg[1]!=pins;
    do execute(v,pins); while (v->pc!=EDGE_WRAP_TARGET);
    assert(v->cycles==2+25*(tick+1) && ~v->reg[7]==tick+1);
    assert(v->produced==before+2*changed);
    if (changed) {
        assert(v->ram[before&(EDGE_WORDS-1)]==pins);
        assert(v->ram[(before+1)&(EDGE_WORDS-1)]==tick);
    }
    v->samples++;
    if (service) drain(v);
}

static uint16_t signals(unsigned tag, const int32_t pos[4]) {
    const unsigned quad[4]={0,1,3,2};
    tag&=31;
    uint16_t word=EDGE_VALID|EDGE_WINDOW|((tag^(tag>>1))<<11);
    for (unsigned j=0;j<4;j++) word|=quad[(unsigned)pos[j]&3]<<(2*j);
    return word;
}

static void sweep(void) {
    puts("edges,offset_ns,initial_phase,direction,expected_x,x,y1,y2,z");
    for (int steps=1;steps<=4;steps++)
    for (int offset=0;offset<200;offset++)
    for (int phase=0;phase<4;phase++)
    for (int sign=-1;sign<=1;sign+=2) {
        bench v={0};
        int32_t pos[4];
        for (int t=0;t<220;t++) {
            int n=0;
            for (int j=0;j<steps;j++) n+=200*t>=10000+offset+1038*j;
            for (int a=0;a<4;a++) pos[a]=phase+a+(a%2?-1:1)*sign*n;
            uint16_t word=signals(4,pos);
            if (t<5) word&=~EDGE_WINDOW;
            if (t>=100 && t<205) word|=EDGE_SHOT;
            sample(&v,t,word,true);
        }
        assert(v.log.state==E_RUN && v.log.frames==1);
        printf("%d,%d,%d,%d,%d",steps,offset,phase,sign,sign*steps);
        for (int a=0;a<4;a++) {
            int recorded=v.log.rows[0].count[a];
            assert(recorded==(a%2?-1:1)*sign*steps);
            printf(",%d",recorded);
        }
        putchar('\n');
    }
}

static void replay(void) {
    bench v={0};
    int32_t pos[4]={0};
    const unsigned origin=20;
    sample(&v,0,EDGE_VALID,true);
    sample(&v,origin,signals(4,pos),true);
    unsigned last=origin;
    for (unsigned i=0;i<EDGE_FRAMES;i++) {
        unsigned tag,tick;
        int goal[4];
        if (scanf("%u%u%d%d%d%d",&tag,&tick,goal,goal+1,goal+2,goal+3)!=6 ||
            tag>=32 || tick>=40u*EDGE_HZ) exit(2);
        unsigned shot=origin+tick;
        if (shot<=last+1000) exit(2);
        int delta[4],max=0;
        for (int a=0;a<4;a++) {
            if (goal[a]<-200000 || goal[a]>200000) exit(2);
            delta[a]=goal[a]-pos[a];
            if (abs(delta[a])>max) max=abs(delta[a]);
        }
        // Spread the integer moves between captures, with a quiet interval at each strobe.
        if (shot-last<5u*(unsigned)max+20) exit(2);
        sample(&v,last+3,signals(tag,pos),true);
        for (int n=1;n<=max;n++) {
            unsigned k=last+4+(uint64_t)n*(shot-last-14)/max;
            for (int a=0;a<4;a++)
                pos[a]+=(int64_t)n*delta[a]/max-(int64_t)(n-1)*delta[a]/max;
            sample(&v,k,signals(tag,pos),true);
        }
        sample(&v,shot,signals(tag,pos)|EDGE_SHOT,true);
        sample(&v,shot+250,signals(tag,pos),true);
        last=shot+250;
    }
    sample(&v,last+100,signals(30,pos)&~EDGE_WINDOW,true);
    edge_output(&v.log);
    if (v.log.state!=E_DONE) exit(3);
}

// A paced host consumer drains one event every service_ticks. It does not
// represent measured CPU performance. Stress all four pairs together.
static void backlog(void) {
    puts("sample_ticks_per_event,service_ticks,events,state,peak_words,decoded_x");
    for (unsigned service=4;service<=8;service+=2)
    for (unsigned interval=6;interval<=200;interval+=194) {
        bench v={0};
        int32_t pos[4]={0};
        sample(&v,0,EDGE_VALID,true);
        sample(&v,5,signals(4,pos),true);
        unsigned n=0;
        for (unsigned t=6;n<20000 && v.log.state==E_RUN;t++) {
            if (t%interval==0 && t>=12) {
                ++n;
                for (int a=0;a<4;a++) pos[a]+=a%2?-1:1;
            }
            sample(&v,t,signals(4,pos),false);
            if (t%service==0 && pending(&v.log,v.produced,v.consumed)) {
                unsigned k=v.consumed&(EDGE_WORDS-1);
                edge_event(&v.log,v.ram[k],v.ram[k+1]);
                v.consumed+=2;
            }
        }
        drain(&v);
        if (service>interval) assert(v.log.state==E_OVERRUN);
        else assert(v.log.state==E_RUN && v.log.count[0]==20000);
        printf("%u,%u,%u,%s,%u,%ld\n",interval,service,n,
               v.log.state==E_OVERRUN?"overrun":"partial",v.log.peak_words,(long)v.log.count[0]);
    }
}

// Exercise simultaneous long runs and the hard limit of sampled quadrature.
static void sustained(void) {
    puts("spacing_ns,per_axis,expected_x,x,y1,y2,z,interpretation");
    for (unsigned test=0;test<2;test++) {
        unsigned spacing=test?30:1038;
        unsigned edges=test?4:100000;
        bench v={0};
        int32_t pos[4]={0};
        sample(&v,0,EDGE_VALID,true);
        sample(&v,10,signals(2,pos),true);
        unsigned stop=(edges*spacing+10000)/200+10;
        for (unsigned t=11;t<=stop;t++) {
            // First edge is 10 ns after the sample at 10000 ns.
            unsigned count=t*200<10010 ? 0 : 1+(t*200-10010)/spacing;
            if (count>edges) count=edges;
            for (int j=0;j<4;j++) pos[j]=j%2?-(int)count:(int)count;
            sample(&v,t,signals(2,pos),true);
        }
        assert(v.log.state==E_RUN);
        printf("%u,%u,%u",spacing,edges,edges);
        for (int j=0;j<4;j++) {
            assert(v.log.count[j]==(test?0:pos[j]));
            printf(",%ld",(long)v.log.count[j]);
        }
        printf(",%s\n",test?"outside model - missed":"ideal drain");
    }
}

// Recreate the OWLAT2 alias trial's original 80 physical-time patterns.
// Only the simulated sampler changes. This is still a partial capture.
static void comparison(void) {
    puts("edges,phase_offset_ns,count");
    for (unsigned edges=1;edges<=4;++edges)
    for (unsigned offset=100;offset<10000;offset+=500) {
        bench v={0};
        int32_t pos[4]={0};
        sample(&v,0,0,true);
        for (unsigned t=0;t<32000;t++) {
            pos[0]=0;
            for (unsigned j=0;j<edges;j++) pos[0]+=200*t>=100000+offset+j*1038;
            unsigned old=t/50;
            unsigned tag=old>=150;
            unsigned high=(old>=50 && old<55)||(old>=250 && old<255);
            sample(&v,t+10,signals(tag,pos)|(high?EDGE_SHOT:0),true);
        }
        assert(v.log.state==E_RUN && v.log.frames==2);
        printf("%u,%u,%ld\n",edges,offset,(long)v.log.rows[1].count[0]);
    }
}

// Four independent streams at the T30 study rates. Motion and tag sources
// are deliberately decoupled so that this measures buffer pressure only.
static void staggered(void) {
    puts("service_cycles,events,state,peak_words,x,y1,y2,z");
    const unsigned step[]={200,200,200,300};
    const unsigned first[]={21,71,121,165};
    const unsigned budget[]={125,250,500,1000,1250,1500,2000};
    for (unsigned j=0;j<sizeof(budget)/sizeof(budget[0]);j++) {
        unsigned period=budget[j]/25;
        bench v={0};
        int32_t pos[4]={0};
        sample(&v,0,EDGE_VALID,true);
        sample(&v,5,signals(4,pos),true);
        unsigned events=0;
        for (unsigned t=6;t<=5000000 && v.log.state==E_RUN;t++) {
            bool change=false;
            for (int a=0;a<4;a++) {
                if (t>=first[a] && (t-first[a])%step[a]==0) {
                    pos[a]+=a==2?-1:1;
                    change=true;
                }
            }
            if (change) {
                sample(&v,t,signals(4,pos),false);
                events++;
            }
            if (t%period==0 && pending(&v.log,v.produced,v.consumed)) {
                unsigned k=v.consumed&(EDGE_WORDS-1);
                edge_event(&v.log,v.ram[k],v.ram[k+1]);
                v.consumed+=2;
            }
        }
        drain(&v);
        assert(v.log.state==E_RUN || v.log.state==E_OVERRUN);
        if (v.log.state==E_RUN)
            for (int a=0;a<4;a++) assert(v.log.count[a]==pos[a]);
        printf("%u,%u,%s,%u",budget[j],events,v.log.state==E_OVERRUN?"overrun":"partial",v.log.peak_words);
        for (int a=0;a<4;a++) printf(",%ld",(long)v.log.count[a]);
        putchar('\n');
    }
}

// Free-running ideal quadrature with no reserved quiet period at exposures.
// Run each initial phase through the actual PIO simulator until a fault or all
// 475 frames. A two-tick change in strobe cadence walks relative phase.
static void asynchronous(bool diagnostics) {
    if (!diagnostics) puts("axis_period_ticks,shot_drift_ticks,initial_phase,frames,result");
    const unsigned periods[]={1000,200};
    for (unsigned rate=0;rate<2;rate++)
    for (unsigned drift=0;drift<=2;drift+=2)
    for (unsigned phase=0;phase<50;phase++) {
        const unsigned period=periods[rate];
        unsigned next[4], shot=10000, action=shot-20, stage=0, frame=0;
        int32_t pos[4]={0};
        unsigned tag=0;
        bool high=false;
        bench v={0};
        sample(&v,0,EDGE_VALID,true);
        sample(&v,10,signals(0,pos),true);
        for (int j=0;j<4;j++) next[j]=period+phase*period/50+j*period/4;
        while(v.log.state==E_RUN) {
            unsigned t=action;
            for (int j=0;j<4;j++) if(next[j]<t) t=next[j];
            for (int j=0;j<4;j++) if(next[j]==t) {
                pos[j]+=j%2?-1:1;
                next[j]+=period;
            }
            bool close=false;
            if (t==action) {
                if(stage==0) {tag=frame; action=shot; stage=1;}
                else if(stage==1) {high=true; action=shot+250; stage=2;}
                else if(stage==2) {
                    high=false;
                    if(++frame==EDGE_FRAMES) {action+=7; stage=3;}
                    else {
                        shot+=((frame%5)?EDGE_REPEAT:1250000-4*EDGE_REPEAT)+drift;
                        action=shot-20;
                        stage=0;
                    }
                } else close=true;
            }
            unsigned word=signals(tag,pos)|(high?EDGE_SHOT:0);
            sample(&v,t,close?word&~EDGE_WINDOW:word,true);
            if(high && t==shot && v.log.state==E_RUN)
                for(int j=0;j<4;j++) assert(v.log.rows[frame].count[j]==pos[j]);
        }
        assert(v.log.state==E_AMBIGUOUS || v.log.state==E_DONE);
        if (diagnostics) {
            trace_output(&v.history,&v.log);
            continue;
        }
        printf("%u,%u,%u,%u,%s\n",period,drift,phase*period/50,v.log.frames,
               v.log.state==E_DONE?"complete":"ambiguous");
    }
}

// Host-only stimulus for the 250 Hz scheduling experiment. The source supplies
// absolute shot ticks, never encoder counts. Generate each actual edge here.
#ifdef OW_FULL_FIELD
typedef struct {
    unsigned first, period, change, second, noise, count;
} stream;

static unsigned edge_at(const stream *s, unsigned axis) {
    unsigned n=s->count;
    uint64_t t=s->first+(uint64_t)n*s->period;
    if (n>s->change)
        t=s->first+(uint64_t)s->change*s->period+(uint64_t)(n-s->change)*s->second;
    if (s->noise) t=t+(n*7+axis+n/11)%3-1;
    return t>40u*EDGE_HZ ? 40u*EDGE_HZ : (unsigned)t;
}

// Simulate a serial consumer. Service completes one pair at a time, with
// optional initial unavailability. Ring overflow still uses the real check.
static void service_until(bench *v, unsigned t, unsigned cost, unsigned *available) {
    while (v->log.state<E_DONE && pending(&v->log,v->produced,v->consumed)) {
        unsigned k=v->consumed&(EDGE_WORDS-1);
        unsigned arrival=v->ram[k+1];
        unsigned finish=(*available>arrival?*available:arrival)+cost;
        if (finish>t) break;
        *available=finish;
        trace_push(&v->history,v->ram[k],arrival);
        edge_event(&v->log,v->ram[k],arrival);
        v->consumed+=2;
    }
}

static int scheduled(void) {
    stream axes[4]={0};
    unsigned next[4], shot[EDGE_FRAMES], total, cost, available;
    if (scanf("%u%u%u",&total,&cost,&available)!=3 || total<1 || total>EDGE_FRAMES ||
        cost>10000 || available>40u*EDGE_HZ) return 2;
    for (unsigned j=0;j<4;j++) {
        stream *s=axes+j;
        if (scanf("%u%u%u%u%u",&s->first,&s->period,&s->change,&s->second,&s->noise)!=5 ||
            s->first<20 || s->period<7 || s->second<7 || s->noise>1) return 2;
        next[j]=edge_at(s,j);
    }
    for (unsigned i=0;i<total;i++)
        if (scanf("%u",shot+i)!=1 || shot[i]>=40u*EDGE_HZ-257 ||
            shot[i]<(i?shot[i-1]+271:31)) return 2;
    char extra;
    if (scanf(" %c",&extra)==1) return 2;

    bench v={0};
    int32_t pos[4]={0};
    sample(&v,0,EDGE_VALID,false);
    service_until(&v,10,cost,&available);
    sample(&v,10,signals(0,pos),false);
    unsigned frame=0, tag=0, stage=0, action=shot[0]-20;
    bool high=false;
    while (v.log.state<E_DONE) {
        unsigned t=action;
        for (int j=0;j<4;j++) if(next[j]<t) t=next[j];
        service_until(&v,t,cost,&available);
        if (v.log.state>=E_DONE) break;
        for (int j=0;j<4;j++) if(next[j]==t) {
            pos[j]+=j%2?-1:1;
            axes[j].count++;
            next[j]=edge_at(&axes[j],j);
        }
        bool close=false;
        if (t==action) {
            if (stage==0) {tag=frame; action=shot[frame]; stage=1;}
            else if (stage==1) {high=true; action+=250; stage=2;}
            else if (stage==2) {
                high=false;
                if (++frame==total) {action+=7; stage=3;}
                else {action=shot[frame]-20; stage=0;}
            } else close=true;
        }
        unsigned word=signals(tag,pos)|(high?EDGE_SHOT:0);
        sample(&v,t,close?word&~EDGE_WINDOW:word,false);
        if (close) {
            service_until(&v,UINT32_MAX,cost,&available);
            break;
        }
    }
    edge_output(&v.log);
    return 0;
}
#endif

// One row per 1 ms motion interval. Source times are independent of signed
// endpoint counts. Every half-count crossing produces a quadrature transition.
#ifdef OW_FULL_FIELD
static unsigned crossing(unsigned n, unsigned count) {
    if (n>=count) return 5000;
    return ((2*n+1)*2500+count-1)/count;
}

static int trajectory(void) {
    bench v={0};
    int32_t pos[4]={0};
    const unsigned origin=20;
    unsigned ms,tag=0;
    if (scanf("%u",&ms)!=1 || !ms || ms>=40000) return 2;
    sample(&v,0,EDGE_VALID,true);
    sample(&v,origin,signals(tag,pos),true);
    for (unsigned k=0;k<ms;k++) {
        unsigned shot,id,base=origin+k*5000;
        int goal[4],direction[4];
        unsigned count[4],used[4]={0};
        if (scanf("%u%u%d%d%d%d",&shot,&id,goal,goal+1,goal+2,goal+3)!=6 ||
            (shot && (shot<2400 || shot>2600)) || id>=32 || (!shot && id)) return 2;
        for (unsigned j=0;j<4;j++) {
            if (goal[j]<-200000 || goal[j]>200000) return 2;
            direction[j]=goal[j]<pos[j]?-1:1;
            count[j]=abs(goal[j]-pos[j]);
            if (count[j]>27) return 2;
        }
        if (shot) {
            tag=id;
            sample(&v,base+1,signals(tag,pos),true);
        }
        unsigned action=shot?shot:5000;
        bool high=false;
        for (;;) {
            unsigned next=action;
            for (unsigned j=0;j<4;j++) {
                unsigned t=crossing(used[j],count[j]);
                if (t<next) next=t;
            }
            if (next==5000) break;
            for (unsigned j=0;j<4;j++) if (crossing(used[j],count[j])==next) {
                pos[j]+=direction[j];
                used[j]++;
            }
            if (next==action) {
                high=!high;
                action=high?shot+250:5000;
            }
            sample(&v,base+next,signals(tag,pos)|(high?EDGE_SHOT:0),true);
            if (v.log.state>E_DONE) {
                edge_output(&v.log);
                return 0;
            }
        }
    }
    char extra;
    if (scanf(" %c",&extra)==1) return 2;
    sample(&v,origin+ms*5000,signals(tag,pos)&~EDGE_WINDOW,true);
    edge_output(&v.log);
    return 0;
}
#endif

static void transport(void) {
    edge_log s={0};
    assert(!pending(&s,1,0) && s.state==E_BOOT); // incomplete DMA pair
    assert(pending(&s,2,0));
    assert(!pending(&s,EDGE_WORDS,0) && s.state==E_OVERRUN); // wrapped during copy
    edge_output(&s);
    for (unsigned fault=0;fault<3;fault++) {
        memset(&s,0,sizeof(s));
        s.frames=EDGE_FRAMES;
        s.state=E_DONE;
        assert(!healthy(&s,fault==0,fault==1,fault==2));
        edge_event(&s,0,0);
        edge_output(&s);
    }
}

int main(int argc, char **argv) {
    if (argc!=2) return 2;
#ifdef OW_FULL_FIELD
    if (!strcmp(argv[1],"trajectory")) return trajectory();
    if (!strcmp(argv[1],"scheduled")) return scheduled();
#endif
    if (!strcmp(argv[1],"sweep")) sweep();
    else if (!strcmp(argv[1],"asynchronous")) asynchronous(false);
    else if (!strcmp(argv[1],"diagnostics")) asynchronous(true);
    else if (!strcmp(argv[1],"trace")) {
        bench v={0};
        unsigned t,b;
        while (scanf("%u%u",&t,&b)==2) {
            if (t<v.samples || (!v.samples && t) || t>=40u*EDGE_HZ || b>UINT16_MAX) return 2;
            sample(&v,t,b,true);
            if (v.log.state>=E_DONE) break;
        }
        trace_output(&v.history,&v.log);
    }
    else if (!strcmp(argv[1],"compare")) comparison();
    else if (!strcmp(argv[1],"transport")) transport();
    else if (!strcmp(argv[1],"staggered")) staggered();
    else if (!strcmp(argv[1],"sustained")) sustained();
    else if (!strcmp(argv[1],"replay")) replay();
    else if (!strcmp(argv[1],"backlog")) backlog();
    else if (!strcmp(argv[1],"events")) {
        edge_log s={0};
        unsigned t,b;
        while (scanf("%u%u",&t,&b)==2) edge_event(&s,b,t);
        edge_output(&s);
    } else return 2;
    return 0;
}
