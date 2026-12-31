// SPDX-License-Identifier: GPL-2.0-or-later
// 1.01 peripheral role. A local downstream host enumerates EP0 only.
// Register, TRB and event layout: vendor Linux drivers/usb/dwc3/core.h.
// There is no passthrough to the computer's USB or mass storage stack.
enum DwcPhase { DWC_CONNECT, DWC_SETUP, DWC_DATA, DWC_STATUS_WAIT, DWC_STATUS };
typedef struct {
    uint8_t *r;
    qemu_irq irq;
    QEMUTimer *timer;
    uint64_t ep[8];
    enum DwcPhase phase;
    unsigned cursor,step;
    bool run,attached,msc,reader;
} DwcHost;
static DwcHost dwc_host;

static void dwc_reader(bool active)
{
    if (active==dwc_host.reader) return;
    if (g_file_set_contents("usb.mode",active?"S":"0",1,NULL))
        dwc_host.reader=active;
}

static bool dwc_ram(uint64_t addr,unsigned size)
{
    return addr>=0x4e0000000ULL && addr<0x4ff000000ULL && size<=0x4ff000000ULL-addr;
}

static void dwc_irq(void)
{
    uint8_t *r=dwc_host.r;
    qemu_set_irq(dwc_host.irq,ldl_le_p(r+0xc40c)!=0 && !(ldl_le_p(r+0xc408)&0x80000000u));
}

static void dwc_event(uint32_t word)
{
    // GEVNTADR/SIZ/COUNT. The gadget driver consumes this ring in its IRQ.
    uint8_t *r=dwc_host.r;
    uint32_t size=ldl_le_p(r+0xc408)&0xffff, count=ldl_le_p(r+0xc40c);
    uint64_t addr=ldq_le_p(r+0xc400);
    if (!dwc_ram(addr,size) || dwc_host.cursor+4>size || count+4>size) return;
    uint32_t data=cpu_to_le32(word);
    cpu_physical_memory_write(addr+dwc_host.cursor,&data,4);
    dwc_host.cursor=(dwc_host.cursor+4)%size;
    stl_le_p(r+0xc40c,count+4);
    dwc_irq();
}

static const uint8_t dwc_requests[][8]={
    {0x80,6,0,1,0,0,18,0}, // Device descriptor
    {0,5,1,0,0,0,0,0},     // SET_ADDRESS
    {0x80,6,0,2,0,0,9,0},  // Configuration header
    {0x80,6,0,2,0,0,0,2},  // Full configuration
    {0,9,1,0,0,0,0,0}      // SET_CONFIGURATION
};

static void dwc_tick(void *opaque)
{
    DwcHost *h=&dwc_host;
    bool plugged=wire && (wire_read(usb_ports)&1);
    timer_mod(h->timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+3000000);
    if (!plugged) {
        if (h->attached) dwc_event(1); // DISCONNECT
        h->attached=h->msc=usb_sd_lun=false;
        dwc_reader(false);
        return;
    }
    if (ldl_le_p(h->r+0xc40c) || (ldl_le_p(h->r+0xc408)&0x80000000u)) return;
    if (!h->attached) {
        if (!h->ep[0] || !(ldl_le_p(h->r+0xc708)&2)) return;
        h->attached=true;
        h->phase=DWC_CONNECT;
        h->step=0;
        stl_le_p(h->r+0xc70c,4); // SuperSpeed
        dwc_event(0x101); // USB_RESET
        return;
    }
    if (h->phase==DWC_CONNECT) {
        dwc_event(0x201); // CONNECT_DONE
        h->phase=DWC_SETUP;
        return;
    }
    if (h->step==ARRAY_SIZE(dwc_requests)) {
        // Temporary MTP and internal flash must never expose the SD image.
        dwc_reader(h->msc && usb_sd_lun);
        return;
    }
    const uint8_t *req=dwc_requests[h->step];
    bool has_data=lduw_le_p(req+6)!=0;
    unsigned ep=h->phase==DWC_DATA || (h->phase>=DWC_STATUS_WAIT && !has_data);
    if (h->phase==DWC_STATUS_WAIT) {
        dwc_event(0x20c0|(ep<<1)); // XFERNOTREADY, status stage
        h->phase=DWC_STATUS;
        return;
    }
    uint64_t addr=h->ep[ep];
    uint8_t trb[16];
    if (!dwc_ram(addr,sizeof(trb))) return;
    cpu_physical_memory_read(addr,trb,sizeof(trb));
    uint64_t ptr=ldq_le_p(trb);
    unsigned size=ldl_le_p(trb+8)&0xffffff,ctrl=ldl_le_p(trb+12),type=(ctrl>>4)&63;
    if (!(ctrl&1)) return; // HWO
    bool setup=h->phase==DWC_SETUP;
    if (setup) {
        if (type!=2 || size!=8 || !dwc_ram(ptr,8)) return;
        h->phase=has_data ? DWC_DATA : DWC_STATUS_WAIT;
    } else if (h->phase==DWC_DATA) {
        if (type!=5 || size>lduw_le_p(req+6) || !dwc_ram(ptr,size)) return;
        // 1.01 exports a single interface. Require SCSI transparent/Bulk-Only.
        uint8_t desc[18];
        if (req[3]==2 && size>=sizeof(desc)) {
            cpu_physical_memory_read(ptr,desc,sizeof(desc));
            h->msc=desc[0]==9 && desc[1]==2 && desc[4]==1 && desc[9]==9 &&
                   desc[10]==4 && desc[14]==8 && desc[15]==6 && desc[16]==0x50;
        }
        h->phase=DWC_STATUS_WAIT;
    } else {
        if (type!=3 && type!=4) return;
        h->phase=DWC_SETUP;
        h->step++;
    }
    h->ep[ep]=0;
    stl_le_p(trb+8,0);
    stl_le_p(trb+12,ctrl&~1u);
    cpu_physical_memory_write(addr,trb,sizeof(trb));
    // The Linux gadget reuses the SETUP TRB itself for the eight bytes.
    if (setup) cpu_physical_memory_write(ptr,req,8);
    dwc_event(0xc040|(ep<<1)); // XFERCOMPLETE, IOC + LST
}

static void dwc_init(FP2Bank *b,DeviceState *ic)
{
    dwc_host.r=b->bytes;
    dwc_host.irq=qdev_get_gpio_in(ic,185);
    dwc_host.timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,dwc_tick,NULL);
}

static uint32_t dwc_device_write(uint8_t *regs, unsigned offset, uint32_t value)
{
    DwcHost *h=&dwc_host;
    if (offset==0xc400) h->cursor=0;
    if (offset==0xc408 || offset==0xc40c) {
        if (offset==0xc40c) {
            uint32_t count=ldl_le_p(regs+offset);
            value=count-MIN(count,value&0xfffc);
        }
        stl_le_p(regs+offset,value);
        dwc_irq();
        return value;
    }
    if (offset==0xc704) { // DCTL
        value&=~(1u<<30);
        bool run=(value&(1u<<31))!=0;
        if (run!=h->run) {
            h->run=run;
            if (run) {
                timer_mod(h->timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+3000000);
                fprintf(stderr,"DWC3 EP0 waiting for SETUP\n");
            } else {
                if (!h->attached && !h->step) fprintf(stderr,"DWC3 EP0 stopped before SETUP\n");
                h->attached=h->msc=usb_sd_lun=false;
                h->step=0;
                dwc_reader(false);
                timer_del(h->timer);
            }
        }
        stl_le_p(regs+0xc70c,run?4:1u<<22);
        return value;
    }
    if (offset<0xc80c || offset>0xc87c || (offset&15)!=12) return value;
    unsigned ep=(offset-0xc80c)/16;
    switch (value&15) {
    case 6: // STARTTRANSFER: DEPCMDPAR0/1 hold the TRB pointer
        h->ep[ep]=((uint64_t)ldl_le_p(regs+offset-4)<<32)|(uint32_t)ldl_le_p(regs+offset-8);
        value|=1u<<16;
        break;
    case 8: // ENDTRANSFER
        h->ep[ep]=0;
        if (value&0x100) dwc_event(0x80001c0|(ep<<1));
        break;
    }
    return value&~0x400u;
}
