// 1002 0x3374, 0x3ed0, 0x4190. Only model register timing with blank input.
static FP2Bank *dce_global;
static QEMUTimer *dce_work[4];
static qemu_irq dce_line;
static unsigned dce_events;
static void dce_irq_update(void)
{
    uint8_t *r=dce_global->bytes;
    qemu_set_irq(dce_line,(ldl_le_p(r)&ldl_le_p(r+8))!=0);
}
static void dce_edge(void *opaque)
{
    unsigned n=GPOINTER_TO_UINT(opaque);
    uint8_t *r=dce_global->bytes;
    stl_le_p(r+8,ldl_le_p(r+8)|(1u<<(9+2*n)));
    if (dce_events++<10) fprintf(stderr,"SENSOR dce=%u\n",n);
    dce_irq_update();
}
static bool dce_write(FP2Bank *bank,hwaddr offset,uint64_t value,unsigned size)
{
    if (!dce_global || size!=4) return false;
    if (bank==dce_global && (offset==0 || offset==4)) {
        uint8_t *r=bank->bytes;
        if (offset==4) stl_le_p(r+8,ldl_le_p(r+8)&~value);
        else stl_le_p(r,value);
        dce_irq_update();
        return true;
    }
    if (bank->base>=0x1e940000 && bank->base<=0x1ea00000 && offset==0x208) {
        unsigned n=(bank->base-0x1e940000)/0x40000;
        if (value&1) timer_mod(dce_work[n],qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+450000);
        else timer_del(dce_work[n]);
    }
    return false;
}
