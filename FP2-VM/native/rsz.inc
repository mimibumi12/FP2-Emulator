// SPDX-License-Identifier: GPL-2.0-or-later
// M20V resize and preceding image stage, control plane only.
// 1002: 0xc9570 / 0xc9630 require idle=2. 0x3622c0 selects outputs.
// IRQ 171 handler 0xcb450 and IRQ 172 handler 0x8fb70 use W1C.
static FP2Bank *rsz_bank;
static qemu_irq rsz_irq, rsz_front_irq;
static QEMUTimer *rsz_timer[3], *rsz_front_timer;
static unsigned rsz_reports;

static void rsz_lines(void)
{
    uint8_t *b=rsz_bank->bytes;
    unsigned pending=0;
    for (unsigned i=0;i<8;i++) {
        uint8_t *r=b+(i<3 ? 0x21000+256*i : 0x22000+256*(i-3));
        pending|=ldl_le_p(r+0x18)&ldl_le_p(r+0x1c);
    }
    qemu_set_irq(rsz_irq,pending!=0);
    qemu_set_irq(rsz_front_irq,(ldl_le_p(b+12)&ldl_le_p(b+16)&0x111)!=0);
}

static void rsz_complete(void *opaque)
{
    unsigned ch=GPOINTER_TO_UINT(opaque);
    uint8_t *b=rsz_bank->bytes;
    uint8_t *src=b+0x21000+ch*256;
    uint32_t ctrl=ldl_le_p(src+4);
    unsigned routes=(ctrl>>8)&31;
    if ((ctrl&3)!=1 || !routes) return;
    stl_le_p(src+4,(ctrl&~3u)|2);
    // +0x7654d8 maps the two source events to +0x3448d0.
    stl_le_p(src+0x1c,ldl_le_p(src+0x1c)|(ldl_le_p(src+0x18)&0x11));
    for (unsigned i=0;i<5;i++) {
        if (!(routes&(1u<<i))) continue;
        uint8_t *out=b+0x22000+i*256;
        uint32_t mask=ldl_le_p(out+0x18);
        if (rsz_reports++<24)
            fprintf(stderr,"RSZ ch=%u dst=%u en=%x src=%x\n",ch,i,mask,ldl_le_p(src+0x18));
        // Output bit 12 supplies the line event consumed at 1002
        // +0x344a2c. Without it +0x3fe8d8 times out once per queued
        // frame before playback or the QR scanner can open.
        stl_le_p(out+0x1c,ldl_le_p(out+0x1c)|(mask&0x101001));
    }
    rsz_lines();
}

static void rsz_front_complete(void *opaque)
{
    uint8_t *b=rsz_bank->bytes;
    if ((ldl_le_p(b+8)&3)!=1) return;
    stl_le_p(b+8,(ldl_le_p(b+8)&~3u)|2);
    stl_le_p(b+16,ldl_le_p(b+16)|(ldl_le_p(b+12)&1));
    rsz_lines();
}

static void rsz_init(DeviceState *ic,FP2Bank *out)
{
    rsz_bank=out;
    rsz_irq=qdev_get_gpio_in(ic,171-32);
    rsz_front_irq=qdev_get_gpio_in(ic,172-32);
    rsz_front_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,rsz_front_complete,NULL);
    for (unsigned i=0;i<3;i++) {
        rsz_timer[i]=timer_new_ns(QEMU_CLOCK_VIRTUAL,rsz_complete,GUINT_TO_POINTER(i));
        stl_le_p(out->bytes+0x21004+256*i,2);
    }
    for (unsigned i=0;i<5;i++) stl_le_p(out->bytes+0x22004+256*i,2);
    stl_le_p(out->bytes+8,2);
}

static bool rsz_write(FP2Bank *bank,hwaddr offset,uint64_t value,unsigned size)
{
    if (!rsz_bank || bank!=rsz_bank || size!=4) return false;
    uint8_t *r=bank->bytes+offset;
    unsigned reg=offset&255;
    bool input=offset>=0x21000 && offset<0x21300;
    bool output=offset>=0x22000 && offset<0x22500;
    if ((input || output) && reg==4) {
        unsigned command=value&3;
        if (input) {
            unsigned ch=(offset-0x21000)>>8;
            if (command==1 && (value&0x1f00)) {
                // Estimated latency. No guest memory or pixels produced.
                timer_mod(rsz_timer[ch],qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+1000000);
            } else timer_del(rsz_timer[ch]);
        }
        if (!command) value|=2;
    } else if (offset==8) {
        if ((value&3)==1)
            timer_mod(rsz_front_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+500000);
        else timer_del(rsz_front_timer);
        if (!(value&3)) value|=2;
    } else if (offset==16 || ((input||output) && reg==0x1c)) {
        value=ldl_le_p(r)&~(uint32_t)value;
    } else if (offset!=12 && !((input||output) && reg==0x18)) {
        return false;
    }
    stl_le_p(r,value);
    rsz_lines();
    return true;
}
