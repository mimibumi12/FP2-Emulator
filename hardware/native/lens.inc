// FP2 1.01 (1002), PMC L-mount controller. The camera owns all lens state
// in guest memory. This device implements only the peripheral register bank.
enum {
    LM_READY=0x10, LM_END=0x20, LM_FIFO=0x40, LM_ACK=0x1000,
    LM_PACKET=81
};
static struct {
    FP2Bank *bank;
    qemu_irq irq[2];
    QEMUTimer *timer;
    int fd;
    uint8_t incoming[255];
    unsigned status, next, remaining, addr, focal10;
    int position, reference;
    unsigned blur;
    bool fresh, reading;
} lm;

// Delays are a virtual clock model, not physical bus measurements. Sequence
// IRQs on acknowledgement so a slow host cannot lose one of the FIFO pages.
static void lm_schedule(unsigned event, unsigned us)
{
    lm.next=event;
    timer_mod(lm.timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+us*1000);
}
static void lm_raise(void *opaque)
{
    // Both GIC inputs read the same latched word. A new descriptor can
    // arrive before IRQ370 reads READY. Never overwrite it with IRQ371's
    // ACK: the earlier ISR would consume the ACK and leave IRQ370 high.
    if (lm.status) return;
    lm.status=lm.next;
    lm.next=0;
    qemu_irq_raise(lm.irq[lm.status==LM_ACK]);
}

// +0xe0654 drains alternating 64-byte FIFO banks, least significant byte
// first. Advanced LC status has a 12-byte prefix (+0x22d8ec).
static void lm_chunk(unsigned page)
{
    uint8_t *fifo=lm.bank->bytes+0x144+page*64;
    unsigned len=MIN(lm.remaining,64);
    memcpy(fifo,lm.incoming+lm.addr,len);
    lm.addr+=len;
    lm.remaining-=len;
    lm_schedule(LM_FIFO,80);
}

// +0x47980/0x47a40 dispatch IRQ 370/371; the original handlers consume
// the latched status at 0x0dff2100 before invoking their callbacks.
static uint32_t lm_status(void)
{
    unsigned event=lm.status;
    if (!event) return 0;
    lm.status=0;
    qemu_irq_lower(lm.irq[event==LM_ACK]);
    if (event==LM_READY && lm.next && !timer_pending(lm.timer)) {
        lm_schedule(lm.next,100);
    } else if (event==LM_ACK) {
        if (lm.reading) lm_chunk(0);
        else lm_schedule(LM_END,120);
    } else if (event==LM_FIFO && !lm.remaining) {
        lm_schedule(LM_END,150);
    } else if (event==LM_END) {
        lm_schedule(LM_READY,100);
    }
    return event;
}

// The bus co-processor is virtual. The 16-byte request and the TX
// payload are consumed by the persistent V020 Thumb program.
static bool lm_read(uint8_t *data, size_t len)
{
    while (len) {
        ssize_t n=read(lm.fd,data,len);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return false;
        data+=n;
        len-=n;
    }
    return true;
}

static void lm_control(uint32_t value)
{
    uint8_t *r=lm.bank->bytes;
    const uint8_t *tx=r+0x11c;
    uint32_t mode=ldl_le_p(r+0x12c);
    if (lm.remaining && lm.reading && (value&4) && !lm.next && !lm.status) {
        lm_chunk((value>>6)&1);
        return;
    }
    // Bit 0 is also retained by configuration writes in the interrupt
    // handler. Only a newly submitted 16-byte header starts a transaction.
    if (!(value&1) || !lm.fresh) return;
    lm.fresh=false;
    if (mode==0x81 || mode==0x82) {
        lm_schedule(LM_READY,mode==0x81 ? 2000 : 500);
        return;
    }
    if (memcmp(tx,"LDAFR",5)) return;
    uint8_t frame[LM_PACKET]={0}, state[9];
    unsigned count=mode==0xee && (tx[6]==5 || tx[6]==9) ? ((value>>8)&255)+1 : 0;
    if (count>64 || lm.fd<0) return;
    memcpy(frame,tx,16);
    frame[16]=count;
    memcpy(frame+17,r+0x144,count);
    if (write(lm.fd,frame,sizeof(frame))!=sizeof(frame) ||
        !lm_read(state,9) || !lm_read(lm.incoming,state[4])) {
        fprintf(stderr,"LENS MCU link ended\n");
        close(lm.fd);
        lm.fd=-1;
        lm_schedule(0x800,100);
        return;
    }
    lm.position=lduw_be_p(state+5);
    lm.reference=lduw_be_p(state+7);
    lm.addr=0;
    lm.remaining=state[4];
    lm.reading=lm.remaining!=0;
    // In advanced LC, logical register 208 is at prefix + 4. Latch the
    // delivered focal sample for the optical input, not a UI position.
    if (tx[6]==9 && lm.remaining==50) {
        unsigned focal=lduw_be_p(lm.incoming+16);
        if (focal>=180 && focal<=400) {
            lm.focal10=focal;
            // The supplied planar image is at infinity. For a lens set
            // to S, the thin-lens blur diameter is f²/(N*(S-f)).
            unsigned distance=ldl_be_p(lm.incoming+18);
            double f=focal/10.0;
            double aperture=exp2(lduw_be_p(lm.incoming+12)/512.0);
            lm.blur=distance>f ? MIN(16.,0.5+f*f*512/(36*aperture*(distance-f))) : 0;
        }
    }
    uint8_t reply[16]={'L','D','A','F','R',0x10};
    memcpy(reply+7,state+5,2);
    memcpy(reply+11,state,4);
    for (int i=0;i<15;i++) reply[15]+=reply[i];
    for (int i=0;i<16;i+=4) stl_be_p(r+0x108+i,ldl_le_p(reply+i));
    lm_schedule(LM_ACK,150);
}

static void lm_init(DeviceState *ic, FP2Bank *bank)
{
    const char *fd=getenv("FP2_LENS_FD");
    if (!fd) return;
    lm.fd=atoi(fd);
    struct timeval timeout={.tv_sec=1};
    setsockopt(lm.fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));
    setsockopt(lm.fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
    lm.bank=bank;
    lm.irq[0]=qdev_get_gpio_in(ic,370-32);
    lm.irq[1]=qdev_get_gpio_in(ic,371-32);
    lm.timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,lm_raise,NULL);
}
