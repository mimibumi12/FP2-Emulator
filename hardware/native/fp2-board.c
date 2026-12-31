// Diagnostic-only subset, not a full production board. GPL-2.0-or-later
#include "qemu/osdep.h"
#include "qemu/error-report.h"
#include "hw/boards.h"
#include "system/address-spaces.h"
#include "hw/core/cpu.h"
#include "hw/arm/machines-qom.h"
#include "qapi/error.h"
#include "system/memory.h"
#include "qemu/bswap.h"

// Sample only the 4.19 console records in the Linux guest's kernel RAM.
static MemoryRegion *linux_ddr, *panel_ddr;
static void sample_panel(void);
static void save_console(void)
{
    if (linux_ddr == NULL || !getenv("FP2_LINUX")) {
        return;
    }
    uint8_t *ram=memory_region_get_ram_ptr(linux_ddr);
    const uint8_t *start=ram+0x1f000000;
    const char *marker="Booting Linux on physical CPU 0x0000000003 [";
    const uint8_t *text=memmem(start,0xc00000,marker,strlen(marker));
    if (!text || text<start+16) {
        return;
    }
    size_t bytes=MIN((size_t)(start+0xc00000-text+16),(size_t)0x20000);
    FILE *out=fopen("console.bin","wb");
    if (out) {
        fwrite(text-16,1,bytes,out);
        fclose(out);
    }
}
static void missing(hwaddr addr, unsigned size, bool write)
{
    fprintf(stderr,"FP2_STOP unmapped=%s address=0x%" HWADDR_PRIx " width=%u\n",
            write?"write":"read",addr,size);
    if (current_cpu) {
        fprintf(stderr,"FP2_CPU core=%d pc=0x%" PRIx64 "\n",current_cpu->cpu_index,
            (uint64_t)CPU_GET_CLASS(current_cpu)->get_pc(current_cpu));
    }
    save_console();
    fflush(stderr);
    exit(24);
}
static uint64_t rd(void *opaque,hwaddr addr,unsigned size)
{
    // FP2 1.01 / 1002: the text-only selector tests its optional icon
    // table at +0x46d1a4 but also probes it at +0x46d2a8 when NULL.
    // The A..Z and 001..999 lists only index words 0..998. Model a
    // pulled-high open bus for this probe alone. Do not map page zero.
    if (addr<=998*4 && !(addr&3) && size==4 && current_cpu &&
        getenv("FP2_CARD") &&
        CPU_GET_CLASS(current_cpu)->get_pc(current_cpu)==0x4d346d2a8ULL) {
        return UINT32_MAX;
    }
    missing(addr,size,false);
    return 0;
}
static void wr(void *opaque,hwaddr addr,uint64_t data,unsigned size)
{
    // Studio: the RTOS event notifier stores a 32-bit result to physical
    // address zero after an SD format. Model an unconnected write cycle,
    // with no storage or readback. Keep diagnostic boards strict.
    if (!addr && size==4 && current_cpu && getenv("FP2_CARD") &&
        CPU_GET_CLASS(current_cpu)->get_pc(current_cpu)==0x4d359691cULL) {
        fprintf(stderr,"FP2 unconnected word write at 0, data=%08x\n",(unsigned)data);
        return;
    }
    missing(addr,size,true);
}
static const MemoryRegionOps missing_ops={
    .read=rd,.write=wr,.endianness=DEVICE_LITTLE_ENDIAN,
    .impl={.min_access_size=1,.max_access_size=8,.unaligned=true},
    .valid={.min_access_size=1,.max_access_size=8,.unaligned=true},
};
static void add_ram(const char *id, hwaddr start, uint64_t bytes)
{
    MemoryRegion *mem = g_new0(MemoryRegion,1);
    memory_region_init_ram(mem,NULL,id,bytes,&error_fatal);
    memory_region_add_subregion(get_system_memory(),start,mem);
    if (start==0x400000000ULL) panel_ddr=mem;
    if (start==0x4c0000000ULL) linux_ddr=mem;
}
static void fp_init(MachineState *m)
{
    MemoryRegion *missing_io=g_new0(MemoryRegion,1);
    memory_region_init_io(missing_io,NULL,&missing_ops,NULL,"fp2-unmapped",1ULL<<40);
    memory_region_add_subregion_overlap(get_system_memory(),0,missing_io,-100);
    add_ram("boot",0x08200000,0x100000);
    add_ram("sram",0x08400000,0x10000);
    add_ram("ddr",0x4c0000000ULL,0x20000000);
    Object *primary=object_new(m->cpu_type);
    if (getenv("FP2_LINUX_ONLY")) {
        object_property_set_bool(primary,"start-powered-off",true,&error_fatal);
    }
    qdev_realize(DEVICE(primary),NULL,&error_fatal);
    object_unref(primary);
}
static void fp_machine_init(MachineClass *mc)
{
    mc->desc="FP2 diagnostic machine";
    mc->max_cpus=1;
    mc->default_ram_size=0x20000000;
    mc->init=fp_init;
    mc->no_serial=mc->no_parallel=mc->no_floppy=mc->no_cdrom=1;
}
DEFINE_MACHINE_WITH_INTERFACES("fp2-diag",fp_machine_init,{TYPE_TARGET_AARCH64_MACHINE},{})

#include "hw/sysbus.h"
#include "hw/qdev-properties.h"
#include "qobject/qlist.h"
static void fp_gic_init(MachineState *m)
{
    fp_init(m);
    DeviceState *cpu = DEVICE(qemu_get_cpu(0));
    DeviceState *ic = qdev_new("arm-gicv3");
    qdev_prop_set_uint32(ic,"revision",3);
    qdev_prop_set_uint32(ic,"num-cpu",1);
    qdev_prop_set_uint32(ic,"num-irq",512);
    qdev_prop_set_bit(ic,"has-security-extensions",object_property_get_bool(OBJECT(cpu),"has_el3",&error_fatal));
    QList *rdlist=qlist_new();
    qlist_append_int(rdlist,1);
    qdev_prop_set_array(ic,"redist-region-count",rdlist);
    SysBusDevice *bus=SYS_BUS_DEVICE(ic);
    sysbus_realize_and_unref(bus,&error_fatal);
    sysbus_mmio_map(bus,0,0x0d000000);
    sysbus_mmio_map(bus,1,0x0d080000);
    for(int i=0;i<4;i++)sysbus_connect_irq(bus,i,qdev_get_gpio_in(cpu,i));
    const int ppi[]={30,27,26,29};
    for(int i=0;i<4;i++)qdev_connect_gpio_out(cpu,i,qdev_get_gpio_in(ic,480+ppi[i]));
    // Register storage for pin mux configuration only, no wire or sensor model
    add_ram("pinctrl-shadow",0xd151000,0x1000);
}
static void fp_gic_machine_init(MachineClass *mc)
{
    fp_machine_init(mc);
    mc->desc="FP2 single CPU + GICv3 + pin control register storage";
    mc->init=fp_gic_init;
}
DEFINE_MACHINE_WITH_INTERFACES("fp2-gic",fp_gic_machine_init,{TYPE_TARGET_AARCH64_MACHINE},{})
#include "qemu/timer.h"
// A free-running 64-bit counter, inferred from high/low/high sampling.
// Use a configurable timebase; it is not measured on hardware.
static uint32_t counter_control=1, counter_rate=24000000;
static uint64_t counter_start, counter_base;
static uint64_t counter_now(void)
{
    if (!(counter_control & 1)) return counter_base;
    uint64_t ns=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)-counter_start;
    return counter_base+ns/1000000000*counter_rate + ns%1000000000*counter_rate/1000000000;
}
static uint64_t counter_read(void *opaque, hwaddr addr,unsigned size){
    uint64_t ticks=counter_now();
    if (size==4 && addr==0) return counter_control;
    if (size==4 && addr==0x20) return counter_rate;
    if (addr==8 && size==4) return (uint32_t)ticks;
    if (addr==12 && size==4) return ticks>>32;
    missing(0xd140000+addr,size,false);
    return 0;
}
static void counter_write(void *opaque,hwaddr addr,uint64_t data,unsigned size){
    if(size==4 && getenv("FP2_FABRIC")) {
        counter_base=counter_now();
        counter_start=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        switch(addr) {
        case 0: counter_control=data; return;
        case 8: counter_base=(counter_base&0xffffffff00000000ULL)|(uint32_t)data; return;
        case 12: counter_base=(counter_base&0xffffffffULL)|(data<<32); return;
        case 0x20: counter_rate=data; return;
        }
    }
    missing(0xd140000+addr,size,true);
}
static MemoryRegionOps counterops={.read=counter_read,.write=counter_write,.endianness=DEVICE_LITTLE_ENDIAN};
// Fixed-rate hypothesis only; unknown clock registers must still stop the run.
static uint64_t pll_read(void *opaque,hwaddr addr,unsigned size){
    if (size==4 && addr==0) return 100;
    if (size==4 && addr==4) return 0;
    if (size==4 && addr==0x40) return getenv("FP2_PLL")[0]=='6'?3:1;
    missing(0xd153000+addr,size,false);
    return 0;
}
static void pll_write(void *opaque,hwaddr addr,uint64_t data,unsigned size){
    missing(0xd153000+addr,size,true);
}
static MemoryRegionOps pllops={.read=pll_read,.write=pll_write,.endianness=DEVICE_LITTLE_ENDIAN};
// M20V paired stop bit / update bit. No side effects on physical devices.
static uint32_t stops[24];
static uint64_t gate_read(void *opaque,hwaddr offset,unsigned size){
    if (size!=4 || offset%4) missing(0xd1520a0+offset,size,false);
    return stops[offset/4];
}
static void gate_write(void *opaque,hwaddr offset,uint64_t data,unsigned size){
    if (size!=4 || offset%4) missing(0xd1520a0+offset,size,true);
    uint32_t update=(data>>1)&0x55555555U;
    stops[offset/4]=(stops[offset/4]&~update)|(data&update);
}
static MemoryRegionOps gateops={.read=gate_read,.write=gate_write,.endianness=DEVICE_LITTLE_ENDIAN};
// The 4-KiB CCU page shares one bus target. Keep clock gate write-mask
// semantics separate from the selector latches within that target.
static uint32_t ccu_words[1024];
static uint64_t ccu_read(void *opaque,hwaddr off,unsigned size)
{
    if(off>=0xa0 && off<0x100) return gate_read(NULL,off-0xa0,size);
    return ldn_le_p((uint8_t *)ccu_words+off,size);
}
static void ccu_write(void *opaque,hwaddr off,uint64_t value,unsigned size)
{
    if(off>=0xa0 && off<0x100) gate_write(NULL,off-0xa0,value,size);
    else stn_le_p((uint8_t *)ccu_words+off,size,value);
}
static const MemoryRegionOps ccu_ops={
    .read=ccu_read,.write=ccu_write,.endianness=DEVICE_LITTLE_ENDIAN
};
#include "peripherals.inc"
#include "display.inc"
#include "idmac.inc"
#include "m20v-timer.inc"
#include "hw/intc/arm_gicv3_common.h"
static GICv3State *fp2_ic;
// With simultaneous direct entry Linux masks SPI 95 after the RTOS
// installs its handler. Release the camera cores after the Linux GIC
// distributor pass. Both guests program their own routing and masks.
static QEMUTimer *rtos_release;
static int64_t release_deadline;

static void release_camera_cores(void *opaque)
{
    int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    if (fp2_ic->gicd_irouter[127]!=3 && now<release_deadline) {
        timer_mod(rtos_release,now+1000000);
        return;
    }
    for (int i=0;i<3;i++) {
        CPUState *cpu=qemu_get_cpu(i);
        cpu->halted=false;
        qemu_cpu_kick(cpu);
    }
}

void fp2_irq_handoff(void);
void fp2_irq_handoff(void)
{
    // Direct EL1 handoff hypothesis. GIC group 1 delivery to the RTOS cores.
    if (!fp2_ic) return;
    if (vip && getenv("FP2_LINUX")) {
        for (int i=0;i<3;i++) qemu_get_cpu(i)->halted=true;
        if (!rtos_release)
            rtos_release=timer_new_ns(QEMU_CLOCK_VIRTUAL,release_camera_cores,NULL);
        int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        release_deadline=now+1000000000;
        timer_mod(rtos_release,now+1000000);
    }
    fp2_ic->gicd_ctlr |= 2;
    memset(fp2_ic->group,0xff,sizeof(fp2_ic->group));
    for (int i=0;i<3;i++) {
        GICv3CPUState *cs=&fp2_ic->cpu[i];
        cs->gicr_igroupr0=UINT32_MAX;
        cs->gicr_waker=0;
        cs->icc_pmr_el1=0xff;
        cs->icc_igrpen[GICV3_G1NS]=1;
    }
}
extern void fp2_model_fp(void);
static void fp_quad_init(MachineState *m)
{
    fp_init(m);
    for(int i=1;i<4;i++){
        Object *core=object_new(m->cpu_type);
        object_property_set_bool(core,"start-powered-off",getenv("FP2_LINUX_ONLY") ? i!=3 : getenv("FP2_SMP") == NULL,&error_fatal);
        if (i==3 && getenv("FP2_LINUX")) {
            object_property_set_int(core,"psci-conduit",1,&error_fatal);
        }
        qdev_realize(DEVICE(core),NULL,&error_fatal);
        object_unref(core);
    }
    DeviceState *ic=qdev_new("arm-gicv3");
    qdev_prop_set_uint32(ic,"revision",3);
    qdev_prop_set_uint32(ic,"num-cpu",4);
    qdev_prop_set_uint32(ic,"num-irq",512);
    qdev_prop_set_bit(ic,"has-security-extensions",object_property_get_bool(OBJECT(qemu_get_cpu(0)),"has_el3",&error_fatal));
    QList *rdlist=qlist_new();
    qlist_append_int(rdlist,4);
    qdev_prop_set_array(ic,"redist-region-count",rdlist);
    SysBusDevice *bus=SYS_BUS_DEVICE(ic);
    sysbus_realize_and_unref(bus,&error_fatal);
    sysbus_mmio_map(bus,0,0x0d000000);
    sysbus_mmio_map(bus,1,0x0d080000);
    for(int j=0;j<4;j++){
        DeviceState *cpu=DEVICE(qemu_get_cpu(j));
        for(int i=0;i<4;i++)sysbus_connect_irq(bus,4*i+j,qdev_get_gpio_in(cpu,i));
        const int ppi[]={30,27,26,29};
        for(int i=0;i<4;i++)qdev_connect_gpio_out(cpu,i,qdev_get_gpio_in(ic,480+j*32+ppi[i]));
    }
    if (getenv("FP2_LINK")) connect_pins(ic);
    else add_ram("pinctrl-shadow",0xd151000,0x1000);
    if(getenv("FP2_CLOCK")){
        MemoryRegion *timer=g_new0(MemoryRegion,1);
        memory_region_init_io(timer,NULL,&counterops,NULL,"system-counter",0x100);
        memory_region_add_subregion(get_system_memory(),0xd140000,timer);
        add_ram("pericommon-shadow",0xe006000,0x1000);
    }
    if(getenv("FP2_PLL")){
        MemoryRegion *pll=g_new0(MemoryRegion,1);
        memory_region_init_io(pll,NULL,&pllops,NULL,"ccu-freq-test",0x1000);
        memory_region_add_subregion(get_system_memory(),0xd153000,pll);
    }
    if(getenv("FP2_FABRIC")){
        MemoryRegion *ccu=g_new0(MemoryRegion,1);
        // 1002 0x39e1d0 reads the sensor clock selector at reset.
        if (getenv("FP2_SENTOP")) ccu_words[0x44/4]|=32;
        // 1002 +0xce89c expects PLL07 running at handoff. The guest
        // takes over clock selection and power sequencing from here.
        if (getenv("FP2_PIPE")) ccu_words[0x40/4]|=0x80;
        memory_region_init_io(ccu,NULL,&ccu_ops,NULL,"ccu-main",0x1000);
        memory_region_add_subregion(get_system_memory(),0xd152000,ccu);
    } else if(getenv("FP2_GATES")){
        MemoryRegion *gates=g_new0(MemoryRegion,1);
        memory_region_init_io(gates,NULL,&gateops,NULL,"ccu-clock-stop",sizeof(stops));
        memory_region_add_subregion(get_system_memory(),0xd1520a0,gates);
    }
    if(!getenv("FP2_FABRIC") && getenv("FP2_CLKSEL"))fp_bank("clksel10",0xd152024,4);
    if(getenv("FP2_TIMER")){
        MemoryRegion *channels=g_new0(MemoryRegion,1);
        memory_region_init_io(channels,NULL,&timerops,NULL,"mlb-timers",0x140);
        memory_region_add_subregion(get_system_memory(),0xe000000,channels);
    }
    if (getenv("FP2_PWM")) {
        if (getenv("FP2_CARD")) exposure_pwm_init(ic);
        else add_ram("pwm-config-shadow",0xe002000,0x1000);
    }
    if(getenv("FP2_DISPLAY")){
        MemoryRegion *dispbank=g_new0(MemoryRegion,1);
        memory_region_init_io(dispbank,NULL,&displayops,NULL,"display-register-test",sizeof(disp));
        memory_region_add_subregion(get_system_memory(),0x16480000,dispbank);
    }
    if(getenv("FP2_EMRESET")) {
        fp_bank("emmc-config-shadow",0x1ba00200,0x40);
        if (!getenv("FP2_FABRIC")) fp_bank("clksel1-9-shadow",0xd152000,0x24);
    }
    // Experimental partial host controller at the offset of the version query.
    // MMC profiles attach only the local, disposable drive created by diagnose.py.
    MemoryRegion *card_dma=NULL;
    if(getenv("FP2_SDHCI")){
        if (getenv("FP2_PHY")) add_ram("exs-adma-sram",0x18000000,0x10000);
        DeviceState *sd=qdev_new("generic-sdhci");
        if (getenv("FP2_PHY")) {
            // ADMA descriptors are addressed relative to EXS SRAM. Transfer
            // buffers refer to the DDR bank selected by the camera's NoC.
            MemoryRegion *space=g_new0(MemoryRegion,1);
            MemoryRegion *sram=g_new0(MemoryRegion,1);
            MemoryRegion *dram=g_new0(MemoryRegion,1);
            memory_region_init(space,NULL,"emmc-dma",1ULL<<32);
            memory_region_init_alias(dram,NULL,"emmc-ddr",get_system_memory(),
                                     0x400000000ULL,1ULL<<32);
            memory_region_init_alias(sram,NULL,"emmc-ram",get_system_memory(),
                                     0x18000000,0x10000);
            memory_region_add_subregion(space,0,dram);
            memory_region_add_subregion_overlap(space,0,sram,1);
            card_dma=space;
            object_property_set_link(OBJECT(sd),"dma",OBJECT(space),&error_fatal);
        }
        if (getenv("FP2_WIDE")) {
            // Embedded 8-bit slot, 200 MHz base clock (DT and EM_CR_BCLKFREQ).
            qdev_prop_set_uint8(sd,"sd-spec-version",3);
            qdev_prop_set_uint64(sd,"capareg",0x157cc8b4ULL);
        }
        SysBusDevice *host=SYS_BUS_DEVICE(sd);
        sysbus_realize_and_unref(host,&error_fatal);
        if (getenv("FP2_WIDE")) {
            // HRS precedes the standard SRS register set in the vendor DT.
            FP2Bank *hrs=fp_bank("emmc-hrs",0x19810000,0x200);
            stl_le_p(hrs->bytes+0xfc,2u<<16);
            sysbus_mmio_map(host,0,0x19810200);
            fp_bank("emmc-srs-extra",0x19810300,0x100);
        } else {
            sysbus_mmio_map(host,0,0x19810000);
        }
        sysbus_connect_irq(host,0,qdev_get_gpio_in(ic,213));
        if (getenv("FP2_MMC")) {
            BusState *bus=qdev_get_child_bus(sd,"sd-bus");
            if (!bus) {
                error_report("Missing embedded SD host");
                exit(1);
            }
            DeviceState *chip=qdev_new("emmc");
            object_property_set_str(OBJECT(chip),"drive","internal",&error_fatal);
            qdev_realize_and_unref(chip,bus,&error_fatal);
        }
    }
    if (getenv("FP2_HANDOFF")) fp2_ic=ARM_GICV3_COMMON(ic);
    if (getenv("FP2_TICK")) wire_timers(ic);
    if(getenv("FP2_SCAN")) panel_init(ic);
    fp_devices(ic);
    if (getenv("FP2_COPY")) register_idma(ic);
    if (getenv("FP2_PANEL")) atexit(sample_panel);
    if (getenv("FP2_SLOTS")) {
        // Studio uses the first UHS-I host and shares the EXS DMA map with eMMC.
        const uint32_t spi[]={189,194};
        for (unsigned i=0;i<2;i++) {
            SysBusDevice *host=SYS_BUS_DEVICE(qdev_new("generic-sdhci"));
            bool inserted=i==0 && getenv("FP2_CARD")!=NULL;
            if (inserted) {
                qdev_prop_set_uint8(DEVICE(host),"sd-spec-version",3);
                qdev_prop_set_uint64(DEVICE(host),"capareg",0x057cc8b4ULL);
                object_property_set_link(OBJECT(host),"dma",OBJECT(card_dma),&error_fatal);
            }
            sysbus_realize_and_unref(host,&error_fatal);
            if (inserted) {
                BusState *bus=qdev_get_child_bus(DEVICE(host),"sd-bus");
                DeviceState *chip=qdev_new("sd-card");
                object_property_set_str(OBJECT(chip),"drive","sdcard",&error_fatal);
                qdev_realize_and_unref(chip,bus,&error_fatal);
                slot_bus=SD_BUS(bus);
                slot_present=sdbus_get_inserted(slot_bus);
                slot_irq=qdev_get_gpio_in(ic,242-32);
            }
            sysbus_mmio_map(host,0,0x19820000+0x4000*i);
            sysbus_connect_irq(host,0,qdev_get_gpio_in(ic,spi[i]));
        }
        fp_bank("exs-config",0x1ba00000,0x200);
        // Keep the short subpage separate. On targets using 1 KiB pages,
        // a full page must start with a page-aligned region offset for TCG.
        fp_bank("exs-aux",0x1ba00240,0x1c0);
        fp_bank("exs-aux-pages",0x1ba00400,0xc00);
        exs_int=fp_bank("exs-int",0x1ba01000,0x1000);
        fp_bank("mmc1-bridge",0x19820100,0x300);
        fp_bank("mmc2-bridge",0x19824100,0x300);
        fp_bank("mmc1-uhs2",0x19828000,0x400);
        fp_bank("mmc2-uhs2",0x1982c000,0x400);
    }
    if(getenv("FP2_FPU"))fp2_model_fp();
    if(getenv("FP2_MISC"))add_ram("misc-top-shadow",0xd150000,0x800);
    if (wire) fp_bank("pmc-lines",0xdffb000,0x1000);
    else add_ram("pmc-pinctrl-shadow",0xdffb000,0x1000);
}
static void fp_quad_machine_init(MachineClass *mc)
{
    fp_machine_init(mc);
    mc->max_cpus=mc->min_cpus=mc->default_cpus=4;
    mc->desc="FP2 four GICv3 redistributors, secondary cores optional";
    mc->init=fp_quad_init;
}
DEFINE_MACHINE_WITH_INTERFACES("fp2-quad",fp_quad_machine_init,{TYPE_TARGET_AARCH64_MACHINE},{})
