// R2Y and AKICK control for blank input. No conversion of physical images.
// RTOS IRQ177/178 enter 0xba080, which clears four pending words with W1C.
static FP2Bank *r2y_bank;
static qemu_irq r2y_lines[2];
static const unsigned r2y_status[]={12,0x8014,0x9044,0x9314};
static unsigned r2y_events;
static void r2y_update(unsigned index, bool boundary)
{
    if (!r2y_bank) return;
    uint8_t *r=r2y_bank->bytes+index*0x80000;
    if (boundary && ((ldl_le_p(r)>>8)&3)==1 && (ldl_le_p(r+0x8004)&3)==1 &&
        (ldl_le_p(r+0x8010)&1)) {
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
static void r2y_init(DeviceState *ic,FP2Bank *bank)
{
    r2y_bank=bank;
    for(int i=0;i<2;i++)
        r2y_lines[i]=qdev_get_gpio_in(ic,177+i-32);
}
