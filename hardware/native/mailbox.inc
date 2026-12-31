// SPDX-License-Identifier: GPL-2.0-or-later
// Based on the SNI IPCU register layout and send/receive protocol in the
// vendor OSS release. Both endpoints must provide their own acknowledgements.
typedef struct {
    MemoryRegion region;
    uint32_t regs[0x1000/4];
    qemu_irq line[16];
    unsigned unit;
    unsigned logged;
    bool model_addresses;
} MailUnit;

static bool usb_sd_lun;

static void refresh_mail(MailUnit *unit)
{
    uint32_t pending[16]={0};
    uint32_t busy=0;
    for (int i=0;i<8;i++) {
        uint32_t *m=unit->regs+0x40+i*32;
        if (m[0]) busy |= 1U<<i;
        uint32_t recipients=(m[2]&1) ? m[6]&~m[10] : 0;
        uint32_t senders=m[14] ? m[0] : 0;
        for (unsigned j=0;j<16;j++) {
            if (recipients&(1u<<j)) pending[j]|=1U<<i;
            if (senders&(1u<<j)) pending[j]|=1U<<(i+16);
        }
    }
    unit->regs[0x900/4]=busy;
    for (int i=0;i<16;i++) {
        // MBADR is latched by the interrupt controller. Keep it stable
        // during service, including when the receiver has cleared DEST.
        if (unit->model_addresses && pending[i]) {
            unsigned mask = (pending[i] | (pending[i] >> 16)) & 0xff;
            unsigned slot = ctz32(mask);
            // Request handlers test bit 12 before clearing the destination.
            uint32_t request = (pending[i] & 0xff) ? (1u<<12) : 0;
            unit->regs[0x80 / 4 + i] = request | (0x100 + slot * 0x80);
        }
        unit->regs[i]=pending[i];
        qemu_set_irq(unit->line[i],pending[i]!=0);
    }
}
static uint64_t mailbox_read(void *opaque,hwaddr addr,unsigned size)
{
    MailUnit *unit=opaque;
    if (addr>=0x80 && addr<0xc0 && unit->logged++<128) {
        fprintf(stderr, "MBADR unit=%u line=%u offset=%x cpu=%d\n",
                unit->unit, (unsigned)(addr-0x80)/4,unit->regs[addr/4],current_cpu->cpu_index);
    }
    return unit->regs[addr/4];
}
static bool linux_ack_seen;
static void mailbox_write(void *opaque,hwaddr addr,uint64_t val,unsigned size)
{
    MailUnit *unit=opaque;
    if (addr<0x100 || addr>=0x500) return;
    unsigned i=(addr-0x100)/128;
    uint32_t *m=unit->regs+0x40+i*32;
    unsigned reg=(addr&127)/4;
    // 1.01 IPCU channel 21, OPEN. Observe the RTOS reply only on ACK:
    // LE64 sector count, read-only byte, removable byte. The internal LUN
    // also presents as USB mass storage, but is not removable.
    if (unit->unit==2 && i==5 && val && m[16]==2 && (reg==2 || reg==12)) {
        usb_sd_lun=false;
        if (reg==12 && m[17]==0xff1a8000 && m[18]==4) {
            uint8_t reply[10];
            cpu_physical_memory_read(0x4ff1a8000ULL,reply,sizeof(reply));
            usb_sd_lun=ldq_le_p(reply)>0 && reply[9]==1;
        }
    }
    switch (reg) {
    case 0:
        if (!val) memset(m,0,16*sizeof(*m));
        else if (!m[0]) m[0]=val;
        break;
    case 4: m[6]|=val;break;
    case 5: m[6]&=~val;break;
    case 8: m[10]|=val;break;
    case 9: m[10]&=~val;break;
    case 12:
        if (unit->unit==2 && current_cpu->cpu_index==3 && val) linux_ack_seen=true;
        m[14]|=val;m[15]=val;break;
    case 13: m[14]&=~val;break;
    default: m[reg]=val;
    }
    if ((reg==2 || reg==5 || reg==12 || reg==13) && val && unit->logged++<128) {
        const char *event=reg==2?"send":reg==5?"receive":reg==12?"ack":"ack-read";
        fprintf(stderr,"MAIL %u %u %s cpu%d\n",unit->unit,i,event,current_cpu->cpu_index);
    }
    refresh_mail(unit);
}
static const MemoryRegionOps mailbox_ops={
    .read=mailbox_read,.write=mailbox_write,.endianness=DEVICE_LITTLE_ENDIAN,
    .valid={.min_access_size=4,.max_access_size=4},
};
static void create_mailboxes(DeviceState *ic)
{
    for (int i=0;i<3;i++) {
        MailUnit *unit=g_new0(MailUnit,1);
        unit->unit=i;
        unit->model_addresses = !getenv("FP2_OLD_MAIL");
        for (int j=0;j<16;j++) {
            unit->line[j]=qdev_get_gpio_in(ic,11+16*i+j);
        }
        memory_region_init_io(&unit->region,NULL,&mailbox_ops,unit,"sni-ipcu",0x1000);
        memory_region_add_subregion(get_system_memory(),0xc851000+i*0x1000,&unit->region);
    }
}
