// SPDX-License-Identifier: GPL-2.0-or-later
// 1.01/1002: IM_B2R_Start 0x89b5c..0x89b9c, ISR 0x8a490,
// event tables 0x757370 and 0x757320. Timing estimate only. No image DMA.
typedef struct {
    uint8_t *regs;
    QEMUTimer *launch;
    qemu_irq irq;
    unsigned index, reports;
} FP2B2R;

static FP2Bank *b2r_bank;
static FP2B2R b2r_pipe[2];
// 1002 +0x416a0/+0x41770 route INTID 206/207 to IM_3DNR_interrupt.
// +0x87ab0 and +0x347120 consume bit 0 as the frame boundary and
// bits 4,8,12 as errors. Keep the latter clear for the virtual blank frame.
static qemu_irq tdnr_lines[2];
static void tdnr_update(unsigned i, bool frame)
{
    uint8_t *r=b2r_bank->bytes+0xc0000+4096*i;
    if(frame&&(ldl_le_p(r+4)&3)==1&&(ldl_le_p(r+12)&1)) {
        stl_le_p(r+16,ldl_le_p(r+16)|1);
    }
    qemu_set_irq(tdnr_lines[i],(ldl_le_p(r+12)&ldl_le_p(r+16)&1)!=0);
}


static void b2r_update(FP2B2R *p)
{
    uint8_t *r=p->regs;
    uint32_t pending=(ldl_le_p(r+0xa40)&ldl_le_p(r+0xa44)) |
                     (ldl_le_p(r+0x804)&ldl_le_p(r+0x808)) |
                     (ldl_le_p(r+0x10)&ldl_le_p(r+0x14));
    qemu_set_irq(p->irq,pending!=0);
}

static void b2r_launch(void *opaque)
{
    FP2B2R *p=opaque;
    uint8_t *r=p->regs;
    if ((ldl_le_p(r+0x800)&0x300)!=0x100) return;
    // The table at +0x757370 drives launch (0x140) and frame end
    // (0x82), consumed by +0x347220/+0x347420. No pixel DMA is modelled.
    uint32_t edge=ldl_le_p(r+0xa40)&0x1c2;
    if (p->reports++<16) {
        fprintf(stderr,"SENSOR b2r%u launch=%x mask=%x front=%x kick=%x\n",
                p->index,edge,ldl_le_p(r+0xa40),ldl_le_p(r+0x804),ldl_le_p(r+0x10));
    }
    if (!edge) return;
    stl_le_p(r+0xa44,ldl_le_p(r+0xa44)|edge);
    b2r_update(p);
}

static void b2r_init(DeviceState *ic,FP2Bank *aux)
{
    b2r_bank=aux;
    for (unsigned ch=0;ch<2;ch++) {
        FP2B2R *p=&b2r_pipe[ch];
        p->index=ch;
        tdnr_lines[ch]=qdev_get_gpio_in(ic,206+ch-32);
        p->regs=aux->bytes+0x20000+ch*0x1000;
        p->irq=qdev_get_gpio_in(ic,175+ch-32);
        p->launch=timer_new_ns(QEMU_CLOCK_VIRTUAL,b2r_launch,p);
        stl_le_p(p->regs+0x800,0x200);
        stl_le_p(p->regs+0xa80,2);
        stl_le_p(p->regs+0xc00,2);
    }
    // 0x366a1c and 0x366a34 call 0xa1e20 and 0xa1f10, which
    // require all four B2B subchannels idle after reset.
    for (unsigned pipe=0;pipe<3;pipe++)
        for (unsigned sub=0x2a00;sub<=0x2d00;sub+=0x100)
            stl_le_p(aux->bytes+pipe*0x8000+sub,2);
}

static bool b2r_write(FP2Bank *bank,hwaddr offset,uint64_t value,unsigned size)
{
    if (bank!=b2r_bank || size!=4) return false;
    if(offset>=0xc0000 && offset<0xc2000 && (offset&4095)<=16) {
        uint8_t *r=bank->bytes+offset;
        if((offset&4095)==16)value=ldl_le_p(r)&~value;
        stl_le_p(r,value);
        tdnr_update((offset-0xc0000)>>12,false);
        return true;
    }
    if (offset<0x18000) {
        unsigned sub=offset&0x7fff;
        if (sub<0x2a00 || sub>0x2d00 || (sub&0xff)) return false;
        if (!(value&3)) value|=2;
        stl_le_p(bank->bytes+offset,value);
        return true;
    }
    if (offset<0x20000 || offset>=0x22000) return false;
    FP2B2R *p=&b2r_pipe[(offset-0x20000)>>12];
    unsigned reg=offset&0xfff;
    uint8_t *ptr=p->regs+reg;
    switch (reg) {
    case 0x800:
        if (!(value&0x300)) value|=0x200;
        if ((value&0x300)==0x100) {
            if ((ldl_le_p(ptr)&0x300)!=0x100)
                timer_mod(p->launch,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+200000);
        } else {
            timer_del(p->launch);
        }
        break;
    case 0xa80: case 0xc00:
        if (!(value&3)) value|=2;
        break;
    case 0xa44: case 0x808: case 0x14:
        value=ldl_le_p(ptr)&~value;
        break;
    case 0xa40: case 0x804: case 0x10:
        break;
    default:
        return false;
    }
    stl_le_p(ptr,value);
    b2r_update(p);
    return true;
}
