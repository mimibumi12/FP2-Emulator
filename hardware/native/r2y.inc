// R2Y/AKICK frame timing and register handoff for the Studio test input.
// RTOS IRQ177/178 enter 0xba080, which clears four pending words with W1C.
static FP2Bank *r2y_bank;
static qemu_irq r2y_lines[2];
static const unsigned r2y_status[]={12,0x8014,0x9044,0x9314};
static unsigned r2y_events;
static QEMUTimer *live_r2y;
// Stock 1002 live view uses pipe 1 (base 0x16380000). Publish the
// active hardware parameters together, without using a COLOR menu index.
static void r2y_profile(const uint8_t *r)
{
    static const unsigned table[]={0x2400,0x2680,0x2880,0x2a80};
    enum { BASE_BYTES=18+4*98, CC0_BYTES=6+6 };
    static uint8_t saved[BASE_BYTES+CC0_BYTES];
    static size_t saved_len;
    size_t len=BASE_BYTES;
    uint8_t frame[sizeof(saved)];
    // +0x35efa0 -> +0xbada0 writes a shared Q10 row and three
    // full-scale strengths for MONO. The color path has zero strengths,
    // even though +0xa0 still holds three copies of [0,1024,0].
    bool mono=ldl_le_p(r+0xc0)==0x04000400 && ldl_le_p(r+0xc4)==1024;
    // +0xc2d30 CC1, +0xc1ac0 gamma control. Each upper/lower output
    // clamp pair is the full [0,16383] range in this configuration.
    if (ldl_le_p(r+0x80)!=0 ||
        (mono ? (memcmp(r+0xa0,r+0xa6,6) || memcmp(r+0xa0,r+0xac,6))
              : (ldl_le_p(r+0xc0) || ldl_le_p(r+0xc4))) ||
        ldl_le_p(r+0x2180)!=1 || ldl_le_p(r+0x2220)!=0xd1 ||
        ldl_le_p(r+0x21c0)!=0x3fff || ldl_le_p(r+0x21c4)!=0x3fff ||
        ldl_le_p(r+0x21c8)!=0x3fff) {
        if (saved_len) unlink("r2y.profile");
        saved_len=0;
        return;
    }
    memcpy(frame,r+0x21a0,18); // 9 signed 12-bit coefficients
    // +0xc1b70, +0xc1e10, +0xc21a0, +0xc2530: 49 knots each.
    for (unsigned i=0;i<ARRAY_SIZE(table);i++)
        memcpy(frame+18+i*98,r+table[i],98);
    if (mono) {
        memcpy(frame+len,r+0xa0,6);
        // +0x35ef50 -> +0xbacc0. Only these three upper bounds are
        // initialized by the wrapper, and only 14-bit values are modeled.
        for (unsigned i=0;i<3;i++) {
            uint32_t clip=ldl_le_p(r+0x60+i*4);
            stw_le_p(frame+len+6+i*2,clip<=16383 ? clip : 0);
        }
        len+=CC0_BYTES;
    }
    if (saved_len==len && !memcmp(saved,frame,len)) return;
    if (g_file_set_contents("r2y.profile",(const char *)frame,len,NULL)) {
        memcpy(saved,frame,len);
        saved_len=len;
    }
}

static void r2y_update(unsigned index, bool boundary)
{
    if (!r2y_bank) return;
    uint8_t *r=r2y_bank->bytes+index*0x80000;
    if (boundary && ((ldl_le_p(r)>>8)&3)==1 && (ldl_le_p(r+0x8004)&3)==1 &&
        (ldl_le_p(r+0x8010)&1)) {
        if (index==1 && getenv("FP2_LIVE") && getenv("FP2_MT")) r2y_profile(r);
        stl_le_p(r+0x8014,ldl_le_p(r+0x8014)|1);
        // IRQ177/178: +0x764310 maps this channel's frame events
        // to +0x35a090. Without the paired outputs the guest waits at
        // +0x3465a8 for LV_POST, then stops the signal generator.
        uint32_t events=ldl_le_p(r+0x9040)&0x131;
        stl_le_p(r+0x9044,ldl_le_p(r+0x9044)|events);
        if (r2y_events++<8) fprintf(stderr,"SENSOR r2y=%u akick=1\n",index);
    }
    uint32_t pending=0;
    for(unsigned i=0;i<ARRAY_SIZE(r2y_status);i++) {
        uint8_t *status=r+r2y_status[i];
        pending|=ldl_le_p(status)&ldl_le_p(status-4);
    }
    qemu_set_irq(r2y_lines[index],pending!=0);
}
static bool r2y_write(FP2Bank *bank, hwaddr offset, uint64_t value, unsigned size)
{
    if (bank!=r2y_bank || size!=4) return false;
    unsigned reg=offset&0x7ffff;
    if (offset==0x88004 && getenv("FP2_LIVE")) {
        stl_le_p(bank->bytes+offset,value);
        if (value==0x11)
            timer_mod(live_r2y,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+800000);
        else timer_del(live_r2y);
        return true;
    }

    for(unsigned i=0;i<ARRAY_SIZE(r2y_status);i++) {
        unsigned status=r2y_status[i];
        if (reg!=status && reg!=status-4) continue;
        uint8_t *r=bank->bytes+offset;
        if (reg==status) value=ldl_le_p(r)&~value;
        stl_le_p(r,value);
        r2y_update(offset>>19,false);
        return true;
    }
    return false;
}

// 1002 +c7a94 starts AKICK after +caeec arms the downstream scaler.
// Finish this job even when the sensor stops for a change of AF mode.
// IRQ178 bits 0 and 5 at +9044 feed the two LV_POST events (+345050,
// +345020). An SG edge alone cannot complete this one-shot transaction.
static void live_r2y_done(void *opaque)
{
    uint8_t *r=r2y_bank->bytes+0x80000;
    if (ldl_le_p(r+0x8004)!=0x11 || (ldl_le_p(r)&0x300)!=0x100) return;
    r2y_update(1,true);
    if (rsz_bank && ldl_le_p(rsz_bank->bytes+0x21004)==0x601)
        timer_mod(rsz_timer[0],qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+1000000);
}

static void r2y_init(DeviceState *ic,FP2Bank *bank)
{
    r2y_bank=bank;
    for(int i=0;i<2;i++)
        r2y_lines[i]=qdev_get_gpio_in(ic,177+i-32);
    live_r2y=timer_new_ns(QEMU_CLOCK_VIRTUAL,live_r2y_done,NULL);
}
