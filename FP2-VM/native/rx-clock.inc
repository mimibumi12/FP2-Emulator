// Local RX candidate clock model. Flag layout follows the RX113 manual;
// the exact MCU in the camera remains to be identified.
#include "system/runstate.h"
#include "system/address-spaces.h"
#include "rx-ports.inc"
static uint8_t sysregs[0x1000];
static int64_t ready_ns[4];
static const unsigned controls[]={0x32,0x2a,0x36,0x2c};
static const unsigned masks[]={1,4,8,32};

// 2000.bin RAM command 0x0b stores a warm-start selector at SRAM 0x300,
// powers down the rails and issues SWRR. Preserve SRAM, not I/O latches.
// On restart the RX boot path tests RSTSR2.SWRF before consuming it.
static bool swrr_pending;
static uint8_t warm_selector;
static void fp_rx_reset(void *opaque)
{
    if (!swrr_pending) return;
    swrr_pending=false;
    memset(sysregs,0,sizeof(sysregs));
    memset(ready_ns,0,sizeof(ready_ns));
    memset(rx_regs,0,sizeof(rx_regs));
    sysregs[0xc0]=4;
    timer_del(riic_byte_timer);
    timer_del(rx_compare);
    reading=pending_index=pending_address=false;
    rx_pos=tx_pos=spi_len=0;
    pa4_sampled=false;
    pa4_level=pa4_edges=0;
    if (wire) {
        wire_set(armed,0);
        wire_set(spi_enabled,0);
        if (wire_read(ready)) {
            wire_set(ready,0);
            wire_count(ready_edges);
        }
        last_clock=wire_read(transactions);
        timer_mod(wire_poll,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+50000);
    }
#ifdef FP2_RX_FLASH_MODEL
    rx_flash_reload(NULL);
#endif
    // The RX gdbsim CPU is not connected to the machine reset tree.
    // rom_ptr() may also still refer to the power-on copy, so sample
    // the actual boot vector from code flash after the peripheral reset.
    CPUState *cpu=qemu_get_cpu(0);
    uint8_t vector[4];
    cpu_reset(cpu);
    cpu_physical_memory_read(0xfffffffc,vector,sizeof(vector));
    cpu_set_pc(cpu,ldl_le_p(vector));
    cpu_physical_memory_read(0x300,&warm_selector,1);
    fprintf(stderr,"RX SWRR reset, retained=%u\n",warm_selector);
}

static uint64_t fp_clock_read(void *opaque,hwaddr addr,unsigned size)
{
    if (addr==0x3c) {
        int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        unsigned flags=0;
        for(unsigned i=0;i<4;i++)
            if (ready_ns[i] && now>=ready_ns[i]) flags|=masks[i];
        return flags;
    }
    return ldn_le_p(sysregs+addr,size);
}
static void fp_clock_write(void *opaque,hwaddr addr,uint64_t val,unsigned size)
{
    if (addr==0xc2 && size==2 && val==0xa501 &&
        (lduw_le_p(sysregs+0x3fe)&0xff02)==0xa502 && !swrr_pending) {
        swrr_pending=true;
        qemu_system_reset_request(SHUTDOWN_CAUSE_GUEST_RESET);
        return;
    }
    if (addr==0xc0 && size==1 && (sysregs[0xc0]&4) && !(val&4)) {
        uint8_t consumed=0;
        cpu_physical_memory_read(0x116b,&consumed,1);
        fprintf(stderr,"RX SWRF cleared, selector=%u latched=%u\n",warm_selector,consumed);
        if (getenv("FP2_UPDATE_DISK") && warm_selector==consumed &&
            (consumed==1 || consumed==2)) {
            if (!g_file_set_contents("power.cycle",(const char *)&consumed,1,NULL))
                error_report("FP2 could not publish the power-cycle request");
        }
        warm_selector=0;
    }
    stn_le_p(sysregs+addr,size,val);
    for(unsigned i=0;i<4;i++) {
        if (addr==controls[i]) {
            ready_ns[i]=val&1?0:qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+50000;
        }
    }
}
static const MemoryRegionOps fp_clock_ops={
    .read=fp_clock_read,.write=fp_clock_write,.endianness=DEVICE_LITTLE_ENDIAN
};

static void fp_rx_devices(MemoryRegion *sysmem, RXICUState *controller)
{
    rx_icu=controller;
    rx_flash_init(sysmem);
    qemu_register_reset_nosnapshotload(fp_rx_reset,NULL);
    rx_compare=timer_new_ns(QEMU_CLOCK_VIRTUAL,rx_compare_tick,NULL);
    if (getenv("RX_BATTERY")) {
        // 12-bit ADC channels scaled by the subcontroller at 0xfffeb4e1.
        stw_be_p(files[0x69]+0x36,2184); // VBAT = 8 V
        stw_be_p(files[0x69]+0x38,2184); // VSYS
        stw_be_p(files[0x69]+0x3c,getenv("FP2_INPUTS")?512:2048); // virtual thermistor
    }
    open_wire();
    if (getenv("RX_RIIC")) {
        // MAX77958 DEVICE_ID, the two USB PD contexts in 2000.bin.
        files[0x25][0]=files[0x27][0]=0x58;
        for (unsigned i=0x25;i<=0x27;i+=2) {
            files[i][0x80]=0x20; // USB-C dual role default
            files[i][0xe0]=1; // one fixed sink profile, 5 V at 500 mA
            stl_le_p(files[i]+0xe1,(100u<<10)|50u);
        }
        files[0x69][0]=0x55; // Charger ID queried by 0xfffedb73.
    }
    if (wire) {
        wire_poll=timer_new_ns(QEMU_CLOCK_VIRTUAL,rx_wire_poll,NULL);
        timer_mod(wire_poll,50000);
        wire_set(rx_live,1);
    }
    riic_byte_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,riic_byte_received,NULL);
    atexit(report_rx);
    if (getenv("RX_EDGE")) {
        line=atoi(getenv("RX_EDGE"));
        if (line!=0 && line!=1 && line!=3 && line!=4) exit(2);
        pin_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,rx_edge,NULL);
        unsigned delay=getenv("RX_DELAY_MS")?atoi(getenv("RX_DELAY_MS")):150;
        timer_mod(pin_timer,(int64_t)delay*1000000);
    }
    MemoryRegion *priorities=g_new0(MemoryRegion,1);
    memory_region_init_io(priorities,NULL,&rx_priority_ops,NULL,"fp2-priorities",256);
    memory_region_add_subregion_overlap(sysmem,0x87300,priorities,2);
    MemoryRegion *clk=g_new0(MemoryRegion,1);
    memory_region_init_io(clk,NULL,&fp_clock_ops,NULL,"fp2-sysreg",sizeof(sysregs));
    memory_region_add_subregion(sysmem,0x80000,clk);
    // RX pin latches, RIIC0 and optional shared serial bus.
    MemoryRegion *ports=g_new0(MemoryRegion,1);
    memory_region_init_io(ports,NULL,&rx_port_ops,NULL,"fp2-ports",0x20000);
    memory_region_add_subregion_overlap(sysmem,0x80000,ports,-1);
    MemoryRegion *filter=g_new0(MemoryRegion,1);
    memory_region_init_ram(filter,NULL,"fp2-irq-filter",8,&error_fatal);
    memory_region_add_subregion_overlap(sysmem,0x87510,filter,2);
}
