#include "hw/irq.h"
// SPDX-License-Identifier: GPL-2.0-or-later
// Partial timer model. Register semantics from SIGMA OSS timer-milbeaut.c.
typedef struct {
    uint32_t ctrl, reload[2];
    uint64_t epoch;
    bool running;
    QEMUTimer *event;
    qemu_irq line;
} MlbChannel;
static MlbChannel channel[20];
// Nanoseconds per 54 timer ticks, shared by deadlines and counter reads.
static uint64_t timer_scale_ns(MlbChannel *ch)
{
    unsigned csl=(ch->ctrl>>10)&3;
    // SG starts PREVD (3) at +39e7f8 and the two lens one-shots
    // (13/14) at +39e818 via +2281b0. +227fe0 schedules both within VD.
    if ((ch==channel+3 || ch==channel+13 || ch==channel+14) && csl<3) {
        // 1002 DD_TMR32_Calculate +dbee0: +e1b60 reads CLKSEL10
        // [31:28] for 54/27/18/13.5 MHz (+72f0b0). +dc4a8 and
        // +dbf00 supply divisors 2/8/32, encoded at +dc3e4.
        unsigned sel=ccu_read(NULL,0x24,4)>>28;
        if (sel<4) return (2000U << (2*csl))*(sel+1);
    }
    // Preserve the existing 27 MHz model outside these verified paths.
    return 4000U<<csl;
}

static uint64_t period_ns(MlbChannel *ch)
{
    uint64_t reload=ch->reload[(ch->ctrl >> 12) & 1];
    return ((reload+1)*timer_scale_ns(ch)+53)/54;
}

// A late host wake-up may leave the preceding VD's lens/pre-VD
// one-shot armed. Do not lose its edge by immediately reloading it.
static bool vd_oneshot_active(void)
{
    static const uint8_t indices[]={3,13,14};
    for (unsigned i=0;i<sizeof(indices);i++) {
        MlbChannel *ch=channel+indices[i];
        // tick() clears running before the guest acknowledges the line.
        // Re-arming in this window would discard the pending interrupt.
        if ((ch->running || (ch->ctrl&4)) && (ch->ctrl&0x18)==8 &&
            period_ns(ch)<8200000)
            return true;
    }
    return false;
}

static void tick(void *opaque)
{
    MlbChannel *ch=opaque;
    if (!ch->running) return;
    static unsigned observed;
    if (ch==channel+3 && (++observed<12 || observed%120==0))
        fprintf(stderr,"PREVD irq %" PRId64 "\n",qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    ch->ctrl |= 4;
    if (ch->ctrl & 8) qemu_irq_raise(ch->line);
    if (ch->ctrl & 16) {
        ch->epoch=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        timer_mod(ch->event,ch->epoch+period_ns(ch));
    } else {
        ch->running=false;
    }
}

static void wire_timers(DeviceState *ic)
{
    // M20V timer@e0000a0 = channel 10, SPI 225. RTOS enables INTID 259 first.
    for (int i=0;i<20;i++) {
        channel[i].line=qdev_get_gpio_in(ic,215+i);
        channel[i].event=timer_new_ns(QEMU_CLOCK_VIRTUAL,tick,&channel[i]);
    }
}
static uint32_t sample_timer(MlbChannel *ch, hwaddr offset)
{
    uint64_t top = ch->reload[(ch->ctrl >> 12) & 1];
    if (!ch->running) return top;
    uint64_t scale=timer_scale_ns(ch);
    uint64_t elapsed=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)-ch->epoch;
    uint64_t ticks=elapsed/scale*54 + (elapsed%scale)*54/scale;
    if (ticks>top) {
        ch->ctrl |= 4U;
        if (!(ch->ctrl & 16U)) return 0;
        ticks%=top+1;
    }
    return top-ticks;
}
static uint64_t mlbread(void *opaque,hwaddr a,unsigned size)
{
    MlbChannel *ch=&channel[a>>4];
    if(size!=4 || a%4) missing(0xe000000+a,size,false);
    uint32_t ticks=sample_timer(ch,a);
    switch(a&15){
    case 0:return ch->ctrl;
    case 4:return ticks;
    default:return ch->reload[(a>>2)&1];
    }
}
static void mlbwrite(void *opaque,hwaddr a,uint64_t val,unsigned size)
{
    MlbChannel *ch=&channel[a>>4];
    if(size!=4 || a%4 || (a&15)==4) missing(0xe000000+a,size,true);
    static unsigned logged;
    if (getenv("FP2_FABRIC") && logged++ < 60) {
        fprintf(stderr,"TMR %u %u %x\n",(unsigned)(a>>4),(unsigned)(a&15),(unsigned)val);
    }
    if((a&15)==0){
        ch->ctrl=val&~1U;
        if((val&3)==3){
            ch->epoch=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
            static unsigned start_count;
            if (ch==channel+3 && (++start_count<12 || start_count%120<2))
                fprintf(stderr,"PREVD start %" PRId64 " period %" PRIu64 "\n",ch->epoch,period_ns(ch));
            ch->running=true;
        }
        if(!(val&2))ch->running=false;
        if (ch->event) {
            if (!(val&4) || !(val&8)) qemu_irq_lower(ch->line);
            if (!ch->running) timer_del(ch->event);
            else if (val&1) timer_mod(ch->event,ch->epoch+period_ns(ch));
        }
    }else ch->reload[(a>>2)&1]=val;
}
static MemoryRegionOps timerops={.read=mlbread,.write=mlbwrite,.endianness=DEVICE_LITTLE_ENDIAN};
