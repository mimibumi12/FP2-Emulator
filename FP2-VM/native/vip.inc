// SPDX-License-Identifier: GPL-2.0-or-later
// VeriSilicon VIP command completion, 1002 1.01. Model the command front
// end and event line only. No neural inference or tracking output is written.
static FP2Bank *vip;
static QEMUTimer *vip_timer;
static uint32_t vip_pending;

static const uint8_t *vip_commands(uint32_t addr, unsigned count)
{
    // Observed page directory: context 0, 16 MiB regions with 1 MiB
    // leaves. Never treat an arbitrary command address as a host pointer.
    if (!panel_ddr || !count || count>8192 || (addr&7) ||
        (addr&0xfffff)+count*8>0x100000) return NULL;
    const uint8_t *ram=memory_region_get_ram_ptr(panel_ddr);
    uint64_t size=memory_region_size(panel_ddr);
    uint64_t table=ldl_le_p(vip->bytes+0x38c);
    if (table+4>size || ldl_le_p(vip->bytes+0x390) ||
        !(ldl_le_p(vip->bytes+0x388)&1)) return NULL;
    uint32_t entry=ldl_le_p(ram+table);
    if (!(entry&1)) return NULL;
    table=(entry&~0xfffu)+4ull*(addr>>24);
    if (table+4>size) return NULL;
    entry=ldl_le_p(ram+table);
    if ((entry&0xf)!=9) return NULL;
    table=(entry&~63u)+4ull*((addr>>20)&15);
    if (table+4>size) return NULL;
    entry=ldl_le_p(ram+table);
    if (!(entry&1)) return NULL;
    uint64_t start=(entry&0xfff00000u)|(addr&0xfffff);
    return start+8*count<=size ? ram+start : NULL;
}

static uint32_t vip_event(uint32_t addr, unsigned count)
{
    // Boot uses a LINK to a second buffer. A normal tracking submission
    // contains LOAD_STATE(0xe01, 0x44) immediately before END.
    for (unsigned depth=0;depth<2;depth++) {
        const uint8_t *cmd=vip_commands(addr,count);
        if (!cmd) return 0;
        unsigned i=0, linked=0;
        while (i<count) {
            uint32_t word=ldl_le_p(cmd+8*i), value=ldl_le_p(cmd+8*i+4);
            if (word==0x08010e01 && value==0x44 && i+1<count &&
                ldl_le_p(cmd+8*i+8)==0x10000000) return 1u<<(value&31);
            if ((word>>27)==1) {
                unsigned words=(word>>16)&1023;
                if (!words) return 0;
                i+=1+words/2;
            } else if (word==0x18000000 || word==0x48000000) {
                i++;
            } else if ((word&0xffff0000)==0x40000000 && i+1==count) {
                linked=word&65535;
                addr=value;
                break;
            } else return 0;
        }
        if (!linked) return 0;
        count=linked;
    }
    return 0;
}

static void vip_line(void)
{
    qemu_set_irq(vip->irq,(ldl_le_p(vip->bytes+0x10)&ldl_le_p(vip->bytes+0x14))!=0);
}

static void vip_done(void *opaque)
{
    stl_le_p(vip->bytes+0x10,ldl_le_p(vip->bytes+0x10)|vip_pending);
    vip_pending=0;
    vip_line();
}

static void vip_init(DeviceState *ic,FP2Bank *bank)
{
    vip=bank;
    // +0x266de8 polls idle. +0x266c94 reads the target at +0x30,
    // compared at +0x280084 with the embedded VPMN model's target.
    stl_le_p(vip->bytes+4,0x7fffffff);
    stl_le_p(vip->bytes+0x30,0x84);
    vip->irq=qdev_get_gpio_in(ic,127-32);
    vip_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,vip_done,NULL);
}

static void vip_write(hwaddr reg,uint32_t value)
{
    if (reg==0x14) {
        vip_line();
    } else if (reg==0x3a4 && (value&0x10000)) {
        uint32_t event=vip_event(ldl_le_p(vip->bytes+0x654),value&65535);
        if (!event) return;
        vip_pending|=event;
        // Approximate device latency. Firmware consumes the interrupt
        // through +0x3e350 and reads the status once at +0x26b97c.
        timer_mod(vip_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+5000000);
    }
}
