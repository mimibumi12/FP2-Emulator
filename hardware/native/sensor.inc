// SPDX-License-Identifier: GPL-2.0-or-later
// Milbeaut IM_PRO signal-generator experiment. 1002 offsets 0xa8040,
// 0xa8060, 0xa8240 and 0x39ec10 define the SG trigger state machine.
// 0xa49d0, 0xa5000, 0xa50f0 are the three corresponding IRQ handlers.
// Frame cadence follows the programmed SG mode. No image generation here.
typedef struct {
    unsigned index;
    QEMUTimer *timer;
    bool active;
    bool second;
    int64_t deadline;
    unsigned ticks;
} FP2SensorSync;

static FP2Bank *sensor_regs;
static FP2SensorSync sensor_sync[4];
enum { AF_HALF_NS=4166667 };
static int64_t sync_half_ns=8333333;
static int64_t sensor_phase_ns(void)
{
    // Both SGs use 2357+3 lines at 30 Hz and 589+3 at 120 Hz.
    // Timer 3 runs at CLKSEL10 / (2, 8, 32). The two PREVD intervals
    // sum to 32.333 ms and 7.333 ms respectively. Only use the fast
    // cadence once both sensor paths have selected the same geometry.
    if (getenv("FP2_DUAL_RATE") && sensor_sync[1].active) {
        const uint8_t *g=sensor_regs->bytes+0x800;
        if (ldl_le_p(g+0x1c)==3 && ldl_le_p(g+0x11c)==3) {
            unsigned lines=ldl_le_p(g+0x18);
            if (ldl_le_p(g+0x118)==lines) {
                if (lines==589) return AF_HALF_NS;
                if (lines==2357) return 16666667;
            }
        }
        return 33333333;
    }
    return sync_half_ns;
}

static qemu_irq sensor_lines[5];
// Keep serial receiver and processing boundaries on a periodic clock.
// Avoid accumulating callback latency. Never replay a backlog of edges
// after a stall, or shorten the guest pre-VD deadline.
static bool paced_sensor;
#if defined(FP2_NATIVE_PACING) && !defined(CONFIG_PPOLL)
extern void fp2_clock_divide(unsigned divisor);
// Account only for time spent waiting for PBLM completion acknowledgements
// from the emulated CPU. No guest RAM, task states or build IDs are involved.
static int64_t phase_asserted, phase_service;
static unsigned phase_divisor=1;
static bool phase_fast;
static void phase_clock(bool fast)
{
    // The 120 Hz program leaves 1 ms between PREVD and the next VD.
    // Use that slack as an emulation budget, not a measured bus latency.
    // Hold the selected pace for the burst, never catch up missed frames.
    const int64_t budget=1000000;
    unsigned rate=1;
    if (fast) {
        rate=phase_divisor;
        if (phase_service>2*budget) rate=3;
        else if (phase_service>budget) rate=MAX(rate,2u);
    } else {
        phase_asserted=0;
    }
    phase_fast=fast;
    phase_service=0;
    if (rate!=phase_divisor) {
        fp2_clock_divide(rate);
        phase_divisor=rate;
    }
}
#endif
static void sensor_next(QEMUTimer *timer, int64_t *deadline)
{
    int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    int64_t phase=sensor_phase_ns();
    // A late half-frame may borrow up to 2.9 ms at high rate, while
    // keeping the next edge in the future. Never replay missed edges.
    int64_t margin=phase==AF_HALF_NS ? 2900000 : phase==33333333 ? 400000 : phase/4;
    int64_t next=*deadline+phase;
    if (!paced_sensor || next<now+phase-margin || next>now+phase)
        next=now+phase;
    *deadline=next;
    timer_mod(timer,next);
}

typedef struct {
    unsigned index;
    unsigned reports;
    uint32_t pending_edge;
    int64_t deadline;
    QEMUTimer *edge;
} FP2LinkRx;
static FP2LinkRx sensor_rx[2];

// 1002: 0x39f1b0 initializes both SLVS-EC receivers, then 0xa82a0
// starts each stream. IRQ183/184 enter 0xa4380. Channel-specific
// status is copied by 0x39d660/0x39d5d0 to the consumer at 0x39f2c0.
static void sensor_rx_update(FP2LinkRx *rx)
{
    uint8_t *r=sensor_regs->bytes+0x1500+rx->index*0x400;
    qemu_set_irq(sensor_lines[3+rx->index], (ldl_le_p(r+8)&ldl_le_p(r+12))!=0);
}

static void sensor_rx_edge(void *opaque)
{
    FP2LinkRx *rx=opaque;
    uint8_t *r=sensor_regs->bytes+0x1500+rx->index*0x400;
    if (((ldl_le_p(r+4)>>14)&3)!=1) return;
    // Stopping SG inhibits the next frame start, but must not discard
    // the matching end of a frame already accepted by this receiver.
    // +3a0890 waits for both link boundaries on an AF mode change.
    if (!sensor_sync[0].active && rx->pending_edge!=0x10) return;
    // Link activity only, with no invented payload or DMA completion.
    uint32_t event=rx->pending_edge;
    stl_le_p(r+8,ldl_le_p(r+8)|event);
    // 0x39f48c handles link activity; 0x39f4ec reports the second
    // boundary for the two-receiver wait at 0x3a0890. The interval is an
    // estimate. Never set interrupt flags in guest task memory.
    rx->pending_edge=event==2 ? 0x10 : 2;
    if (sensor_sync[0].active) sensor_next(rx->edge,&rx->deadline);
    if (rx->reports++<32)
        fprintf(stderr,"SENSOR link=%u edge=%x mask=%x ns=%" PRId64 "\n",
                rx->index,event,ldl_le_p(r+12),qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    sensor_rx_update(rx);
}

static bool sensor_rx_write(hwaddr offset,uint32_t value)
{
    unsigned index=(offset-0x1400)>>10;
    unsigned reg=(offset-0x1400)&0x3ff;
    FP2LinkRx *rx=&sensor_rx[index];
    uint8_t *r=sensor_regs->bytes+offset;
    // 0xa4774 and 0xa47fc..0xa4814 acknowledge PCS, INTN, LINK,
    // MAC0 and MAC1 status with W1C. Keep the guest's initial clear
    // writes from becoming spurious PCS and packet error interrupts.
    if (reg==0x24 || reg==0x110 || reg==0x118 || reg==0x11c ||
        reg==0x208 || reg==0x210 || reg==0x218 || reg==0x21c) {
        stl_le_p(r,ldl_le_p(r)&~value);
        return true;
    }
    if (reg==0x104 || reg==0x204) {
        unsigned command=(value>>14)&3;
        if (reg==0x104) {
            if (command==1 && ((ldl_le_p(r)>>14)&3)!=1) {
                rx->deadline=0;
                rx->pending_edge=2;
                timer_mod(rx->edge,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+100000);
            } else if (command!=1) timer_del(rx->edge);
        }
        if (command==0) value |= 2u<<14;
    } else if (reg==0x108) {
        value=ldl_le_p(r)&~value;
    } else if (reg!=0x10c && reg!=0) {
        return false;
    }
    stl_le_p(r,value);
    if (rx->reports++<32)
        fprintf(stderr,"SENSOR link=%u off=%x now=%x ns=%" PRId64 "\n",
                index,reg,value,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    sensor_rx_update(rx);
    return true;
}
// IRQ199, 1002 0xa6150. The guest ISR fans out to the statistics
// consumers (0x3a29f0), including AE/AWB and the associated write windows.
#include <math.h>
// SPI0 sensor writes: 81, big-endian address, little-endian data.
// +db298 clocks the bytes, +db43c deasserts chip select. Retain only
// the exposure registers in the repeated live-view sequence.
static struct {
    unsigned n,addr;
    uint8_t reg[0x60];
} sensor_spi;

static void sensor_serial(unsigned off,unsigned value)
{
    if (off==0x3c) sensor_spi.n=0;
    if (off!=0) return;
    switch (sensor_spi.n) {
    case 0:
        if (value!=0x81) return;
        break;
    case 1: sensor_spi.addr=value<<8;break;
    case 2: sensor_spi.addr|=value;break;
    default:
        if (sensor_spi.addr<sizeof(sensor_spi.reg))
            sensor_spi.reg[sensor_spi.addr]=value;
        sensor_spi.addr++;
    }
    sensor_spi.n++;
}
static void meter_measure(const uint8_t *window,const uint8_t *writer);

static qemu_irq sensor_stat_irq;
static unsigned stat_reports;
static void sensor_stat_update(void)
{
    uint8_t *r=sensor_regs->bytes;
    uint32_t pending=0;
    for (int i=0;i<2;i++) {
        uint8_t *af=r+0x22000+i*0x2000;
        pending|=ldl_le_p(af+8)&ldl_le_p(af+12)&1;
    }
    for (int i=0;i<4;i++) {
        uint8_t *a=r+0x26000+i*0x100;
        pending|=ldl_le_p(a+0xc0)&ldl_le_p(a+0xc4)&1;
    }
    for (int i=0;i<6;i++) {
        uint8_t *a=r+0x26a00+i*0x100;
        pending|=ldl_le_p(a+0x1c)&ldl_le_p(a+0x20)&1;
    }
    pending|=ldl_le_p(r+0x20060)&ldl_le_p(r+0x20068)&0x4000;
    qemu_set_irq(sensor_stat_irq,pending!=0);
}
// With an electronic lens fitted, entering USB storage drains the PAS
// queue. PBLM is started separately (1002 0xb6a4c), even when live view
// is stopping. Its completion shares IRQ199 (0xa646c, 0x3a2760). Model
// completion latency, not a focus measurement or a change to image data.
static FP2Bank *pblm;
static QEMUTimer *pblm_timer;
static void pblm_update(void)
{
    uint8_t *r=pblm->bytes+0x4000, *status=sensor_regs->bytes+0x20060;
    bool pending=ldl_le_p(r+0x24)&ldl_le_p(r+0x2c)&1;
    stl_le_p(status,(ldl_le_p(status)&~0x4000u)|(pending?0x4000:0));
    sensor_stat_update();
}

static void phase_measure(const uint8_t *regs);
static void contrast_measure(uint8_t *af);
static void contrast_tiles(int channel);

static void pblm_done(void *opaque)
{
    uint8_t *r=pblm->bytes+0x4000;
    phase_measure(r);
    stl_le_p(r+4,0);
    stl_le_p(r+0x20,1);
    stl_le_p(r+0x24,ldl_le_p(r+0x24)|1);
#if defined(FP2_NATIVE_PACING) && !defined(CONFIG_PPOLL)
    if (phase_fast && (ldl_le_p(r+0x2c)&1))
        phase_asserted=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
#endif
    pblm_update();
}

static bool pblm_write(unsigned offset,uint32_t value)
{
    uint8_t *r=pblm->bytes;
    switch (offset) {
    case 0x4004:
        stl_le_p(r+offset,value);
        if (value&1) timer_mod(pblm_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+150000);
        else timer_del(pblm_timer);
        return true;
    case 0x4028: // ISR acknowledges with W1C before the callback.
#if defined(FP2_NATIVE_PACING) && !defined(CONFIG_PPOLL)
        if (phase_asserted && (value&1) && (ldl_le_p(r+0x4024)&1)) {
            phase_service+=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)-phase_asserted;
            phase_asserted=0;
        }
#endif
        stl_le_p(r+0x4024,ldl_le_p(r+0x4024)&~value);
        break;
    case 0x402c:
        stl_le_p(r+offset,value);
        break;
    default: return false;
    }
    pblm_update();
    return true;
}

static void sensor_stat_tick(void)
{
    uint8_t *r=sensor_regs->bytes;
    uint32_t active=0;
    // Paired AF statistics windows. 0x3a1870 starts both, 0x3a13c0
    // reports their individual bits to StatAF after IRQ199.
    for (int i=0;i<2;i++) {
        uint8_t *af=r+0x22000+i*0x2000;
        if ((ldl_le_p(af)&3)==1 && (ldl_le_p(af+8)&1)) {
            stl_le_p(af+12,ldl_le_p(af+12)|1);
            contrast_measure(af);
            contrast_tiles(i);
            active|=1u<<(10+i);
        }
    }
    for (int i=0;i<4;i++) {
        uint8_t *a=r+0x26000+i*0x100;
        if ((ldl_le_p(a)&3)==1 && (ldl_le_p(a+0xc0)&1)) {
            stl_le_p(a+0xc4,ldl_le_p(a+0xc4)|1);
            active|=1u<<i;
        }
    }
    for (int i=0;i<6;i++) {
        uint8_t *a=r+0x26a00+i*0x100;
        if ((ldl_le_p(a)&3)==1 && (ldl_le_p(a+0x1c)&1)) {
            stl_le_p(a+0x20,ldl_le_p(a+0x20)|1);
            if (i==0) meter_measure(r+0x26000,a);
            active|=1u<<(4+i);
        }
    }
    if (active && stat_reports++<42)
        fprintf(stderr,"SENSOR stat=%x ns=%" PRId64 "\n",active,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    sensor_stat_update();
}

static bool sensor_stat_write(unsigned offset,uint32_t value)
{
    unsigned reg=offset&255;
    bool ae=offset>=0x26000 && offset<0x26400;
    bool pw=offset>=0x26a00 && offset<0x27000;
    uint8_t *r=sensor_regs->bytes+offset;
    // 0x3a0fcc requires idle (2) before 0xb5f30 can start an AE/AWB window.
    bool af=offset==0x22000 || offset==0x24000;
    if ((af || (ae && !reg)) && !(value&3)) value|=2;
    if ((ae && reg==0xc4) || (pw && reg==0x20) || offset==0x2200c ||
        offset==0x2400c || offset==0x27314 || offset==0x27414 ||
        (offset>=0x26600 && offset<0x26a00 && reg==8)) {
        stl_le_p(r,ldl_le_p(r)&~value);
    } else if (af || offset==0x22008 || offset==0x24008 || (ae && (reg==0xc0 || !reg)) || (pw && (reg==0x1c || !reg))) {
        stl_le_p(r,value);
    } else return false;
    if ((ae || pw) && stat_reports++<42)
        fprintf(stderr,"SENSOR stat_reg=%x write=%x ns=%" PRId64 "\n",offset,value,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    sensor_stat_update();
    return true;
}
// PAS window boundaries share IRQ200. The first and second groups of the
// ISR are distinct. Only raise the second group for enabled, running lanes.
static qemu_irq pas_irq;
static unsigned pas_events;
static void pas_clock(bool edge)
{
    unsigned active=0;
    for (unsigned k=0;k<8;k++) {
        uint8_t *a=sensor_regs->bytes+0x30000+k*4096;
        unsigned enable=ldl_le_p(a+0x71c)&1;
        if (edge && enable && (ldl_le_p(a+0x700)&3)==1)
            stl_le_p(a+0x720,ldl_le_p(a+0x720)|1);
        if (enable & ldl_le_p(a+0x720)) active|=1u<<k;
    }
    if (edge && active && pas_events++<8) fprintf(stderr,"SENSOR pas=%x\n",active);
    qemu_set_irq(pas_irq,active!=0);
}
// Paired image output boundaries. The callback at 0xa5650 acknowledges
// both pending words together through INTID 190.
static qemu_irq stream_irq;
static void stream_clock(bool edge)
{
    uint8_t *r=sensor_regs->bytes;
    unsigned pending=0;
    static unsigned events;
    for(unsigned i=0;i<2;i++) {
        uint8_t *a=r+0x109000+0x800*i;
        unsigned mask=ldl_le_p(a+0x10c)&1;
        if (edge && mask && (ldl_le_p(a)&3)==1)
            stl_le_p(a+0x110,ldl_le_p(a+0x110)|1);
        pending|=(ldl_le_p(a+0x110)&mask)<<i;
    }
    // IRQ190 second group 0xa56e0..0xa586c, completion bit only.
    for (unsigned i=0;i<10;i++) {
        uint8_t *a=r+0x10c800+0x100*i;
        unsigned mask=ldl_le_p(a+0x10)&1;
        if (edge && mask && (ldl_le_p(a)&3)==1)
            stl_le_p(a+0x14,ldl_le_p(a+0x14)|1);
        pending|=(ldl_le_p(a+0x14)&mask)<<(i+2);
    }
    if (edge && pending && events++<8)
        fprintf(stderr,"SENSOR pair=%x\n",pending);
    qemu_set_irq(stream_irq,pending!=0);
}
// LDCHA sequencing only. A grid generator is not implemented. Keep all
// outputs in guest DDR, never dereference any address supplied by the guest.
static qemu_irq ldc_irq;
static QEMUTimer *ldc_timer;
static void ldc_boundary(void *opaque)
{
    uint8_t *r=opaque;
    stl_le_p(r+0x800,0);
    qemu_irq_pulse(ldc_irq);
    fprintf(stderr,"SENSOR ldc irq380\n");
}
static void ldc_command(FP2Bank *b, unsigned offset,uint32_t val)
{
    uint8_t *r=b->bytes+0x10000;
    if (offset==0x808 || offset==0x928) {
        if (val&1) timer_del(ldc_timer);
    } else if (offset==0x800 && (val&1) && (ldl_le_p(r+0x300)&1)) {
        uint64_t addr=((uint64_t)((ldl_le_p(r+0x98)>>12)&255)<<28) |
                      (ldl_le_p(r+0x314)&0xfffffff);
        uint32_t total=ldl_le_p(r+0x310)&0xffffff;
        if (total && addr>=0x400000000ULL && addr+total<=0x4c0000000ULL)
            timer_mod(ldc_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+1000000);
    }
}
static unsigned sensor_reports;

static void sensor_lines_update(void)
{
    const uint8_t *r=sensor_regs->bytes;
    uint32_t sg=ldl_le_p(r+0x160)&ldl_le_p(r+0x164);
    uint32_t input=ldl_le_p(r+0xf8)&ldl_le_p(r+0x100);
    uint32_t local=0;
    for (unsigned i=0;i<4;i++) {
        unsigned base=0x800+i*0x100;
        local|=ldl_le_p(r+base+4)&ldl_le_p(r+base+8);
    }
    for (unsigned i=0;i<8;i++) {
        uint8_t *a=sensor_regs->bytes+0x5800+256*i;
        local|=ldl_le_p(a+4)&ldl_le_p(a+8)&16;
    }
    qemu_set_irq(sensor_lines[0],local!=0);
    qemu_set_irq(sensor_lines[1],(sg&0x01010101)!=0 || (input&1));
    qemu_set_irq(sensor_lines[2],(sg&0x10101010)!=0);
}

static bool vd_oneshot_active(void);
static bool lm_transfer_pending(int64_t vd, int64_t now);
static void lm_frame_clock(unsigned slots);
static void lm_sample_optics(void);
static void contrast_expose(bool fast);

static void sensor_sync_tick(void *opaque)
{
    FP2SensorSync *s=opaque;
    uint8_t *r=sensor_regs->bytes;
    if (!s->active) return;
    // +39e818: SG1 VD is the reference edge for lens timers 13/14.
    // Keep the motor clock independent of the number of serial queries.
    // In the matching 120 Hz mode both comparators share a crystal.
    // Drive both from one deadline to avoid relative drift under load.
    bool paired=s->index<=1 && sensor_sync[0].active && sensor_phase_ns()==AF_HALF_NS;
#if defined(FP2_NATIVE_PACING) && !defined(CONFIG_PPOLL)
    // Geometry can change without a stop command.
    if (phase_fast && !s->index && !paired) phase_clock(false);
#endif
    if (paired && s->index) return;
    static int64_t vd;
    if (paired && !s->second) {
        int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        if (now-vd<3*AF_HALF_NS && (vd_oneshot_active() || lm_transfer_pending(vd,now))) {
            timer_mod(s->timer,now+50000);
            return;
        }
        vd=now;
#if defined(FP2_NATIVE_PACING) && !defined(CONFIG_PPOLL)
        if (paced_sensor) phase_clock(true);
#endif
        lm_frame_clock(2);
    } else if (s->index==1 && !s->second && sensor_phase_ns()==16666667 &&
               sensor_sync[0].active) {
        lm_frame_clock(8);
    }
    // Two independently enabled comparator groups per SG. Their physical
    // line positions and source clock are not calibrated. Do not raise
    // the local fault IRQ or any capture/DMA-complete events.
    uint32_t bit=1u<<((s->index*8)+(s->second?4:0));
    uint32_t enabled=ldl_le_p(r+0x160);
    if (paired) bit|=bit<<8;
    bit&=enabled;
    if (bit) {
        stl_le_p(r+0x164,ldl_le_p(r+0x164)|bit);
        sensor_lines_update();
    }
    if (!s->index && s->second) {
        if (unlikely(af_trace!=NULL)) af_log("sensor %u %u",ldl_le_p(r+0x818),ldl_le_p(r+0x918));
        // The first receiver group is connected to IRQ181. Its ISR at
        // 0x39d70c reports a boundary separately from the SG comparators.
        if (getenv("FP2_BOUNDARY") && (ldl_le_p(r+0xf8)&1) &&
            ((ldl_le_p(r+0x1504)>>14)&3)==1 &&
            ((ldl_le_p(r+0x1904)>>14)&3)==1) {
            stl_le_p(r+0x100,ldl_le_p(r+0x100)|1);
            sensor_lines_update();
        }
        // The IRQ180 handler at 0xa4cdc passes the eight enabled bit-4
        // events to 0x398ed0. Each is a separate image receiver channel.
        if (getenv("FP2_IMGRX")) {
            unsigned arrived=0;
            for (unsigned i=0;i<8;i++) {
                uint8_t *a=r+0x5800+256*i;
                // External sync mode can be armed by the per-lane mask.
                if ((ldl_le_p(a+4)&16) && sensor_sync[1].active && ((ldl_le_p(r+0x1504)>>14)&3)==1) {
                    stl_le_p(a+8,ldl_le_p(a+8)|16);
                    arrived|=1u<<i;
                }
            }
            static unsigned logged;
            if (arrived && logged++<8)
                fprintf(stderr,"SENSOR image=%x\n",arrived);
            sensor_lines_update();
        }
        // IM_B2R stays armed while the live-view pipeline is streaming.
        // Each SG frame supplies another input edge, even when there was
        // no new write to START. The original UI waits for the next frame
        // after leaving a menu or switching STILL/CINE (1002 +0x573b10).
        // b2r_launch checks RUN and the guest mask; no DMA data is injected.
        if (b2r_bank) {
            for (unsigned i=0; i<ARRAY_SIZE(b2r_pipe); i++) {
                b2r_launch(&b2r_pipe[i]);
                tdnr_update(i,true);
            }
        }
        if (paired) lm_sample_optics();
        contrast_expose(paired);
        sensor_stat_tick();
        pas_clock(true);
        stream_clock(true);
        r2y_update(0,true);
        if (!getenv("FP2_LIVE") || !r2y_bank || ldl_le_p(r2y_bank->bytes+0x88004)!=0x11)
            r2y_update(1,true);
    }
    if (s->ticks++<6) {
        fprintf(stderr,"SENSOR phase=%x enable=%x ns=%" PRId64 "\n",
                bit,enabled,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    }
    s->second=!s->second;
    if (paired) {
        // Both generators stop and re-arm at the mode change.
        sensor_sync[1].second=s->second;
    }
    sensor_next(s->timer,&s->deadline);
    if (paired && s->second) {
        // The readout belongs to this VD. Compressing its first half
        // after a late ISR would sample the motor before mid-exposure.
        timer_mod(s->timer,vd+AF_HALF_NS);
    }
    if (paired && !s->second) {
        // A delayed host wake-up must not re-arm the timers before
        // PREVD (7.333 ms) and the 7.033 ms serial read complete.
        // Recover phase gradually, keeping 0.8 ms of the 1 ms guard.
        int64_t earliest=vd+2*AF_HALF_NS-200000;
        if (s->deadline<earliest) timer_mod(s->timer,earliest);
    }
}

static bool sensor_write(FP2Bank *bank,hwaddr offset,uint64_t value,unsigned size)
{
    if (bank!=sensor_regs || size!=4) return false;
    uint8_t *r=bank->bytes;
    if (offset>=0x10c800 && offset<0x10d200 &&
        ((offset&255)==0x10 || (offset&255)==0x14)) {
        uint8_t *a=bank->bytes+offset;
        if ((offset&255)==0x14) value=ldl_le_p(a)&~value;
        stl_le_p(a,value);
        stream_clock(false);
        return true;
    }
    if (getenv("FP2_IMGRX") && offset>=0x5800 && offset<0x6000 && (offset&255)<=8) {
        uint8_t *a=bank->bytes+offset;
        if ((offset&255)==8) value=ldl_le_p(a)&~value;
        if (!(offset&255) && !(value&3)) value|=2;
        stl_le_p(a,value);
        sensor_lines_update();
        return true;
    }
    if ((offset>=0x2c00 && offset<0x3000 && (offset&255)==8) ||
        (offset>=0x4000 && offset<0x5200 && (offset&255)==8) ||
        (offset>=0x6000 && offset<0x6200 && (offset&255)==8) ||
        (offset>=0x7000 && offset<0x7800 && (offset&255)==0x20)) {
        uint8_t *a=bank->bytes+offset;
        stl_le_p(a,ldl_le_p(a)&~value);
        return true;
    }
    if (offset>=0x3000 && offset<0x3800 && (offset&0x1ff)==0xa8) {
        uint8_t *a=bank->bytes+offset;
        stl_le_p(a,ldl_le_p(a)&~value);
        return true;
    }
    if (offset==0x109110 || offset==0x109910 || offset==0x10910c || offset==0x10990c) {
        uint8_t *a=bank->bytes+offset;
        if ((offset&255)==0x10) value=ldl_le_p(a)&~value;
        stl_le_p(a,value);
        stream_clock(false);
        return true;
    }
    if (offset>=0x30000 && offset<0x38000) {
        uint8_t *a=bank->bytes+offset;
        switch(offset&0xfff) {
        case 0x700: if (!(value&3)) value|=2; break;
        case 0x720: case 0x914: case 0x1c: value=ldl_le_p(a)&~value; break;
        case 0x71c: case 0x910: break;
        default:return false;
        }
        stl_le_p(a,value);
        pas_clock(false);
        return true;
    }
    if (offset>=0x22000 && offset<0x27500) return sensor_stat_write(offset,value);
    if (offset>=0x1400 && offset<0x1c00) return sensor_rx_write(offset,value);
    bool channel=offset>=0x800 && offset<0xc00;
    unsigned reg=offset&255;
    if (channel && !reg) {
        FP2SensorSync *s=&sensor_sync[(offset-0x800)>>8];
        unsigned command=value&3;
        if (command==3) return false;
        bool enable=command==1;
        if (s->active!=enable) {
            // A paired SG1 has no independent timer. Resume it if the
            // host firmware stops only SG0, rather than losing its edges.
            if (!enable && !s->index && sensor_sync[1].active &&
                !timer_pending(sensor_sync[1].timer)) {
                sensor_sync[1].deadline=0;
                sensor_next(sensor_sync[1].timer,&sensor_sync[1].deadline);
            }
            s->deadline=0;
            s->active=enable;
#if defined(FP2_NATIVE_PACING) && !defined(CONFIG_PPOLL)
            if (s->index<=1) phase_clock(false);
#endif
            if (!enable && s->index==1) lm_frame_clock(0);
            // A receiver may remain armed across a change of SG mode.
            // Restart the link clock when its input clock returns.
            if (!s->index) for (unsigned k=0;k<2;k++) {
                FP2LinkRx *rx=&sensor_rx[k];
                // Leave an in-flight link end armed until its own
                // receiver is stopped (or the next SG start re-arms it).
                if (enable || rx->pending_edge!=0x10) timer_del(rx->edge);
                if (enable && ((ldl_le_p(r+0x1504+0x400*k)>>14)&3)==1) {
                    rx->deadline=0;
                    rx->pending_edge=2;
                    timer_mod(rx->edge,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+1000000);
                }
            }
            s->second=false;
            if (enable) {
                timer_mod(s->timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+100000);
            } else {
                timer_del(s->timer);
            }
        }
        stl_le_p(r+offset,(value&~3u)|(enable?1u:2u));
        fprintf(stderr,"SG %u command=%u\n",s->index,command);
        if (sensor_reports++<50) {
            fprintf(stderr,"SENSOR sg=%u cmd=%u en=%x local=%x timing=%x/%x ns=%" PRId64 "\n",
                    s->index,command,ldl_le_p(r+0x160),ldl_le_p(r+offset+4),
                    ldl_le_p(r+offset+0x18),ldl_le_p(r+offset+0x20),
                    qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
        }
        return true;
    }
    if (offset==0x164 || (channel && reg==8) || offset==0x100 ||
        offset==0x104 || offset==0x1a0) {
        stl_le_p(r+offset,ldl_le_p(r+offset)&~(uint32_t)value);
    } else if (offset==0x160 || (channel && reg==4)) {
        stl_le_p(r+offset,value);
    } else {
        return false;
    }
    if (sensor_reports++<50)
        fprintf(stderr,"SENSOR reg=%x write=%x\n",(unsigned)offset,(unsigned)value);
    sensor_lines_update();
    return true;
}

static void sensor_init(DeviceState *ic,FP2Bank *bank)
{
    if (!getenv("FP2_SENSOR")) return;
    sensor_regs=bank;
    if (getenv("FP2_IMGRX"))
        for (unsigned i=0;i<8;i++) stl_le_p(bank->bytes+0x5800+i*256,2);
    for(unsigned i=0;i<4;i++) stl_le_p(bank->bytes+0x3000+i*512,2);
    paced_sensor=getenv("FP2_MT") && getenv("FP2_LIVE");
    if (getenv("FP2_SYNC30")) sync_half_ns=16666667;
    stl_le_p(bank->bytes+0x22000,2);
    stl_le_p(bank->bytes+0x24000,2);
    static const unsigned idle[]={0x2a00,0x2b00,0x2c00,0x2d00,0x2e00,0x2f00,
        0x4000,0x4100,0x4400,0x4500,0x4800,0x4900,0x4c00,0x4d00,0x5000,0x5100,
        0x6000,0x6100,0xe800,0xe900,0xea00,0xeb00,0x26400,0x26500};
    for(unsigned i=0;i<ARRAY_SIZE(idle);i++) stl_le_p(bank->bytes+idle[i],2);
    for(unsigned i=0;i<8;i++) {
        stl_le_p(bank->bytes+0x7000+256*i,2);
        stl_le_p(bank->bytes+0x7800+2048*i,2);
    }
    stream_irq=qdev_get_gpio_in(ic,190-32);
    pas_irq=qdev_get_gpio_in(ic,200-32);
    for(unsigned i=0;i<8;i++) stl_le_p(bank->bytes+0x30700+i*4096,2);
    sensor_stat_irq=qdev_get_gpio_in(ic,199-32);
    for (unsigned i=0;i<4;i++) stl_le_p(bank->bytes+0x26000+0x100*i,2);
    for (unsigned i=0;i<5;i++) sensor_lines[i]=qdev_get_gpio_in(ic,180+i-32);
    for (unsigned i=0;i<2;i++) {
        FP2LinkRx *rx=&sensor_rx[i];
        rx->index=i;
        rx->edge=timer_new_ns(QEMU_CLOCK_VIRTUAL,sensor_rx_edge,rx);
        stl_le_p(bank->bytes+0x1504+i*0x400,2u<<14);
        stl_le_p(bank->bytes+0x1604+i*0x400,2u<<14);
    }
    for (unsigned i=0;i<4;i++) {
        FP2SensorSync *s=&sensor_sync[i];
        s->index=i;
        s->timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,sensor_sync_tick,s);
    }
}
