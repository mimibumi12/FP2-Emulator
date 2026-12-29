// Local RX candidate clock model. Flag layout follows the RX113 manual;
// the exact MCU in the camera remains to be identified.
#include "rx-ports.inc"
static uint8_t sysregs[0x1000];
static int64_t ready_ns[4];
static const unsigned controls[]={0x32,0x2a,0x36,0x2c};
static const unsigned masks[]={1,4,8,32};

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
