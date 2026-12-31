// RX diagnostic I/O and virtual pin latches
#include "hw/irq.h"
#include "wire.inc"
#include "rx-flash.inc"
static QEMUTimer *wire_poll;
static uint32_t last_req,last_clock;
static uint32_t pa4_edges,pa4_level;
static bool pa4_sampled;
static unsigned tx_pos,rx_pos,spi_len;
static uint8_t tx_fifo[16],rx_fifo[16];
static bool pending_address, pending_index;
static uint8_t target, position[128], files[128][256];
static unsigned riic_count;
static bool reading;
static RXICUState *rx_icu;
static uint8_t rx_regs[0x20000];
static uint8_t priority[256];
static uint64_t samples[20];
static unsigned edges;
static unsigned line;
static uint8_t virtual_input[20];
static QEMUTimer *pin_timer;

/* Model inferred from the 1.01 RX firmware: PE3 services both PD
 * controllers, PE4 services the charger. Keep PE3 high at idle in
 * PIDR and the ICU so the first falling edge is visible. */
static void rx_pd_irq(void)
{
    static bool high, initialized;
    if (!wire) return;
    bool idle=true;
    for (unsigned i=0x25;i<=0x27;i+=2) {
        uint8_t *pd=files[i];
        for (unsigned j=4;j<=7;j++)
            if (pd[j]&~pd[j+12]) idle=false;
    }
    if (initialized && high==idle) return;
    initialized=true;
    high=idle;
    if (idle) virtual_input[14]&=~8u;
    else virtual_input[14]|=8u;
    qemu_set_irq(qdev_get_gpio_in(DEVICE(rx_icu),67),idle);
}

/* Local usb.host byte: bit 0 = lower 10G port (0x27), bit 1 = upper
 * port (0x25). Model a standard downstream port without a PD contract.
 * MAX77958 data sheet pp. 49-54. RX reports the two ports separately
 * to the main CPU in its reply to the 0x25 serial query. */
static void rx_usb_poll(void)
{
    static uint8_t previous;
    uint8_t mask=0;
    int fd=open("usb.host",O_RDONLY|O_NOFOLLOW);
    if (fd>=0) {
        ssize_t n=read(fd,&mask,1);
        close(fd);
        if (n!=1 || mask>3) return;
    }
    if (mask==previous) return;
    for (unsigned port=0;port<2;port++) {
        if (!((previous^mask)&(1u<<port))) continue;
        bool plugged=mask&(1u<<port);
        uint8_t *pd=files[port ? 0x25 : 0x27];
        pd[0x08]=plugged ? 0x10 : 0; // VbADC: 5 V
        pd[0x0a]=plugged ? 0x81 : 0; // VBUS present, SDP
        pd[0x0c]=plugged ? 0x51 : 0; // CC1, default current, sink
        pd[0x04]|=0x32; // VBUSDetI, VbADCI, ChgTypI
        pd[0x05]|=0x0d; // CCPinStatI, CCIStatI, CCStatI
        fprintf(stderr,"RX_USB %s %s\n",port?"AUX":"10G",plugged?"attached":"detached");
    }
    wire_set(usb_ports,mask);
    previous=mask;
    rx_pd_irq();
}

static void rx_edge(void *unused)
{
    unsigned port=line<=1 ? 3 : 14;
    virtual_input[port]^=1u<<line;
    bool level=(virtual_input[port]>>line)&1;
    qemu_set_irq(qdev_get_gpio_in(DEVICE(rx_icu),64+line),level);
    fprintf(stderr,"RX_EXT %u %d\n",line,level);
    unsigned hold_ms=getenv("RX_HOLD_MS")?atoi(getenv("RX_HOLD_MS")):450;
    if (++edges<2) timer_mod(pin_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+hold_ms*1000000LL);
}
static void report_rx(void)
{
    fprintf(stderr,"RIIC_END %x %x %x %x\n",rx_regs[0x8307],rx_regs[0x8309],rx_regs[0x8301],rx_regs[0x8304]);
    for (unsigned i=0;i<256;i++) {
        if (rx_icu->ier[i/8]&(1<<(i%8))) {
            fprintf(stderr,"RX_ENABLED %u priority=%u pending=%u\n",i,priority[i],rx_icu->ir[i]);
        }
    }
    for(unsigned i=0;i<20;i++) if (samples[i]) fprintf(stderr,"PIDR %x %" PRIu64 "\n",i,samples[i]);
    for(unsigned i=0;i<20;i++)
        if (rx_regs[0xc000+i]||rx_regs[0xc060+i])
            fprintf(stderr,"RX_PORT %x %02x %02x %02x\n",i,rx_regs[0xc000+i],rx_regs[0xc020+i],rx_regs[0xc060+i]);
}

static uint64_t read_priority(void *opaque,hwaddr addr,unsigned size)
{
    return priority[addr];
}
static void set_priority(void *opaque,hwaddr addr,uint64_t value,unsigned size)
{
    unsigned index=addr<16 ? addr : rx_icu->map[addr];
    priority[addr]=value&15;
    if(index<sizeof(rx_icu->ipr)) rx_icu->ipr[index]=value&15;
}
static const MemoryRegionOps rx_priority_ops={
    .read=read_priority,.write=set_priority,.endianness=DEVICE_LITTLE_ENDIAN,
    .valid={.min_access_size=1,.max_access_size=1},
};

static uint8_t traced[0x20000];
// RIIC0 receive, transmit and event interrupt lines.
static void riic_irq(void)
{
    uint8_t flags=rx_regs[0x8309] & rx_regs[0x8307];
    qemu_set_irq(qdev_get_gpio_in(DEVICE(rx_icu),246),(flags&0x1f)!=0);
    qemu_set_irq(qdev_get_gpio_in(DEVICE(rx_icu),247),(flags&0x20)!=0);
    qemu_set_irq(qdev_get_gpio_in(DEVICE(rx_icu),249),(flags&0x40)!=0);
    qemu_set_irq(qdev_get_gpio_in(DEVICE(rx_icu),248),(flags&0x80)!=0);
}
static QEMUTimer *riic_byte_timer;
static void riic_byte_received(void *opaque)
{
    if (!reading) return;
    rx_regs[0x8309]|=0x20;
    qemu_irq_raise(qdev_get_gpio_in(DEVICE(rx_icu),247));
}
static void rx_wire_step(void)
{
    uint32_t request=wire_read(requests);
    if (request!=last_req) {
        last_req=request;
        wire_set(sampled_requests,request);
        wire_count(sub_seen);
    }
    uint32_t clock=wire_read(transactions);
    if (clock!=last_clock && wire_read(spi_enabled) && wire_read(armed)) {
        unsigned n=wire_read(clocks)==4 ? 4 : 1;
        if (n>spi_len-rx_pos || clock-last_clock!=n) return;
        if (n==4) {
            stl_le_p(rx_fifo+rx_pos,wire_read(arm_word));
            wire_set(sub_word,ldl_le_p(tx_fifo+rx_pos));
        } else {
            rx_fifo[rx_pos]=wire_read(arm_byte);
            wire_set(sub_byte,tx_fifo[rx_pos]);
        }
        rx_pos+=n;
        last_clock=clock;
        if (rx_pos==spi_len) {
            rx_regs[0x8383]|=0x80;
            rx_pos=tx_pos=0;
            wire_set(armed,0);
            if (rx_regs[0x8380]&0x80)
                qemu_irq_pulse(qdev_get_gpio_in(DEVICE(rx_icu),45));
        }
        wire_set(duplex,clock);
    }
}
static void rx_wire_poll(void *opaque)
{
    static int64_t next_usb;
    int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    rx_wire_step();
    if (now>=next_usb) {
        next_usb=now+20000000;
        rx_usb_poll();
    }
    timer_mod(wire_poll,now+50000);
}
static uint64_t rx_io_read(void *opaque, hwaddr addr, unsigned size)
{
    // The SRAM updater polls its own RSPI status without interrupts.
    // Service an actual pending transfer here as well as on the idle timer.
    if (wire && spi_len==16 && addr==0x8383) rx_wire_step();
    if ((addr==0xc043 || addr==0xc04e) && traced[addr]<60) {
        fprintf(stderr,"RX_PIN %x %" PRId64 "\n",(unsigned)addr,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
        traced[addr]+=2;
    }
    if (!(traced[addr] & 1)) {
        fprintf(stderr,"RXR %05x %u\n",0x80000+(unsigned)addr,size);
        traced[addr]|=1;
    }
    // RIIC0 SCL/SDA both pulled high on an idle bus.
    if (addr==0x8313 && reading) {
        qemu_irq_lower(qdev_get_gpio_in(DEVICE(rx_icu),247));
        if (pending_index) {
            pending_index=false;
            rx_regs[0x8309]&=~0x20;
            timer_mod(riic_byte_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+90000);
            return 0xff;
        }
        uint8_t reg=position[target]++;
        uint8_t data=files[target][reg];
        if ((target==0x25 || target==0x27) && reg>=4 && reg<=7) {
            files[target][reg]=0; // MAX77958 UIC_INT family, read-to-clear
            rx_pd_irq();
        }
        rx_regs[0x8309]&=~0x20;
        if (rx_regs[0x8301]&0x80)
            timer_mod(riic_byte_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+90000);
        return data;
    }
    if (wire && addr==0x8384 && (rx_regs[0x8383]&0x80)) {
        unsigned n=MIN(size,spi_len-rx_pos);
        uint32_t word=ldn_be_p(rx_fifo+rx_pos,n);
        wire_count(sub_received);
        rx_pos+=n;
        if (rx_pos==spi_len) {
            rx_pos=0;
            rx_regs[0x8383]&=~0x80;
        }
        return word;
    }
    if (addr==0x8300) return rx_regs[addr]|3;
    if (addr>=0xc040 && addr<0xc060) {
        unsigned port=addr-0xc040;
        samples[port]++;
        uint8_t direction=rx_regs[0xc000+port];
        uint8_t inputs=rx_regs[0xc0c0+port];
        if (getenv("RX_PULLUP")) inputs=255;
        if (getenv("RX_STANDBY")) {
            if (port==3) inputs|=2; // P31 unpressed
            if (port==14) inputs|=0x18; // no charger or PD interrupt asserted
        }
        inputs ^= virtual_input[port];
        if (wire && port==10) {
            // Both levels and missed boundaries come from a single atomic
            // observation: the line starts low and each transition increments.
            uint32_t edges=wire_read(requests);
            unsigned level=edges&1;
            // In polling mode the two QEMU processes may be scheduled
            // around an entire PA4 frame boundary. Preserve one real
            // low-high-low pulse rather than losing both transitions.
            bool burst=rx_regs[0x838b]==0x23;
            bool enabled=rx_regs[0x8380]&0x40;
            if (burst && enabled && pa4_level) {
                // The RAM loop samples deassertion both while polling
                // the data register and at end-of-frame. Keep the observed
                // high level until the driver closes this transfer.
                level=1;
                edges=pa4_edges;
            } else if (pa4_sampled && !level && !pa4_level &&
                       (uint32_t)(edges-pa4_edges)>=2) {
                level=1;
                edges--;
            }
            pa4_sampled=true;
            pa4_edges=edges;
            pa4_level=level;
            // 0x356 waits for PA4 before re-enabling RSPI. Reads in the
            // previous receive loop (0x5c6) cannot arm the next burst.
            if (level || !(rx_regs[0x8380]&0x40))
                wire_set(rx_request_sampled,edges);
            inputs=(inputs & ~16u) | (level<<4);
            wire_count(reads);
        }
        return (rx_regs[0xc020+port] & direction) | (inputs & ~direction);
    }
    return ldn_le_p(rx_regs+addr,size);
}
// The 2000 firmware's power sequencer arms compare A at +0x744e,
// waits on the event posted by IRQ 129, then stops it at +0x74c8.
// Its delay routine +0xa375 uses 500 counts per millisecond on this clock.
static QEMUTimer *rx_compare;
static void rx_compare_arm(void)
{
    timer_del(rx_compare);
    if (!(rx_regs[0x8680]&0x40) || rx_regs[0x8600]!=0x22) return;
    unsigned count=lduw_le_p(rx_regs+0x8610);
    unsigned match=lduw_le_p(rx_regs+0x8618);
    unsigned ticks=((match-count)&65535)+1;
    timer_mod(rx_compare,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+2000ULL*ticks);
}
static void rx_compare_tick(void *opaque)
{
    stw_le_p(rx_regs+0x8610,0);
    rx_regs[0x860a]|=1;
    if (rx_regs[0x8608]&1) qemu_irq_pulse(qdev_get_gpio_in(DEVICE(rx_icu),129));
    rx_compare_arm();
}
static void rx_io_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    if (addr==0x4080) {
        static unsigned count;
        if (count++<4096) fprintf(stderr,"RX_CONSOLE %02x\n",(unsigned)val&255);
        return;
    }
    static unsigned buslog;
    if ((addr>=0x8300 && addr<0x8314 && buslog++<150) || traced[addr]<10) {
        fprintf(stderr,"RXW %05x %u %x\n",0x80000+(unsigned)addr,size,(unsigned)val);
        traced[addr]+=2;
    }
    if (wire && addr==0xc02e && (rx_regs[0xc00e]&2) &&
        (val&2) && !(rx_regs[addr]&2)) {
        wire_count(rx_event_pulses);
    }
    if (wire && addr==0xc02e && (rx_regs[0xc00e]&4)) {
        uint32_t level=(val>>2)&1;
        if (level!=wire_read(ready)) {
            wire_set(ready,level);
            wire_count(ready_edges);
        }
    }
    if (wire && addr==0x8383) {
        // Error flags clear on zero. FIFO ready flags belong to hardware.
        rx_regs[addr]&=(val|0xf2);
        return;
    }
    if (wire && addr==0x8380) {
        wire_set(spi_enabled,(val>>6)&1);
        if ((val&0x40) && !(rx_regs[0x8380]&0x40)) {
            // SPDCR 0x20 in the byte driver; 0x23 in the RAM updater,
            // which writes and reads four successive longwords per burst.
            spi_len=rx_regs[0x838b]==0x23 ? 16 : 1u<<(rx_regs[0x838b]&3);
            rx_regs[0x8383]|=0x20;
            if (val&0x20) qemu_irq_pulse(qdev_get_gpio_in(DEVICE(rx_icu),46));
        } else if (!(val&0x40)) {
            rx_pos=tx_pos=0;
            wire_set(armed,0);
        }
    }
    if (wire && addr==0x8384 && spi_len && tx_pos<spi_len) {
        unsigned n=MIN(size,spi_len-tx_pos);
        stn_be_p(tx_fifo+tx_pos,n,val);
        tx_pos+=n;
        if (tx_pos==spi_len) {
            // Transfer the data register to the shift register. The next
            // TX-empty interrupt enables the driver's receive buffer.
            rx_regs[0x8383]|=0x20;
            if (rx_regs[0x8380]&0x20) qemu_irq_pulse(qdev_get_gpio_in(DEVICE(rx_icu),46));
            wire_set(armed,1);
        }
    }
    if (addr==0x8301 && (val & 6)) {
        pending_address=true;
        reading=false;
        rx_regs[addr]=0xe0;
        rx_regs[0x8309]|=0x84;
    } else if (addr==0x8301 && (val&8)) {
        rx_regs[addr]=0;
        timer_del(riic_byte_timer);
        rx_regs[0x8309]=8;
    } else if (addr==0x8312) {
        qemu_irq_lower(qdev_get_gpio_in(DEVICE(rx_icu),248));
        if(pending_address) {
            target=(val>>1)&127;
            pending_address=false;
            pending_index=true;
            reading=val&1;
            if(riic_count++<64) fprintf(stderr,"RIIC %02x %c\n",target,reading?'R':'W');
        } else if (pending_index) {
            static unsigned queries;
            if (queries++<96) fprintf(stderr,"RX_INDEX %02x %02x\n",target,(unsigned)val);
            position[target]=val;
            pending_index=false;
        } else {
            uint8_t reg=position[target]++;
            files[target][reg]=val;
            if (target==0x69 && reg==0x1c) files[target][reg]&=0x7f; // CHGCC_WR_EN self clears
            if ((target==0x25 || target==0x27) && reg==0x41) {
                uint8_t *pd=files[target];
                uint8_t op=pd[0x21];
                static unsigned commands;
                if (commands++<64) fprintf(stderr,"RX_PD %02x %02x\n",target,op);
                memset(pd+0x52,0,32);
                switch (op) {
                case 1: case 3: case 5: case 7: case 9: case 0x0d:
                    pd[0x52]=pd[0xa0+op];
                    break;
                case 2: case 4: case 6: case 8: case 10: case 0x0e:
                    pd[0xa0+op-1]=pd[0x22];
                    break;
                case 0x24: memcpy(pd+0xb0,pd+0x22,3); break;
                case 0x33: memcpy(pd+0xc0,pd+0x22,29); break;
                case 0x3e: memcpy(pd+0x52,pd+0xe0,29); break;
                case 0x3f: memcpy(pd+0xe0,pd+0x22,29); break;
                case 0x55: memcpy(pd+0x52,pd+0x80,23); break;
                case 0x56: memcpy(pd+0x80,pd+0x22,23); break;
                default: op=0; break;
                }
                if (op) {
                    pd[0x51]=op;
                    pd[0x04]|=0x80; // APCmdResI
                }
            }
            if ((target==0x25 || target==0x27) &&
                (reg==0x41 || (reg>=0x10 && reg<=0x13))) rx_pd_irq();
            static unsigned writes;
            if (writes++<64) fprintf(stderr,"RX_REG %02x %02x %02x\n",target,reg,(unsigned)val);
        }
        if(getenv("RX_RIIC") && (target==0x69 || target==0x25 || target==0x27)) {
            rx_regs[0x8309]=reading ? 0x20 : 0xc0;
        } else {
            rx_regs[0x8309]=0x10;
        }
    } else {
        stn_le_p(rx_regs+addr,size,val);
    }
    if (addr==0x8680 || addr==0x8600 || addr==0x8610 || addr==0x8618) rx_compare_arm();
    if (addr>=0x8300 && addr<0x8320) riic_irq();
}
static const MemoryRegionOps rx_port_ops={
    .read=rx_io_read,.write=rx_io_write,.endianness=DEVICE_LITTLE_ENDIAN
};
