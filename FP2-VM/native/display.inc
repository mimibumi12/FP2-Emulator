// SPDX-License-Identifier: GPL-2.0-or-later
// Shadow registers by default. The optional scanout follows output 1 only.
static uint32_t disp[0x18000/4];
static unsigned disp_count;
static QEMUTimer *panel_scan, *osd_commit;
static bool slot6_pending;
static qemu_irq panel_line;
static unsigned refreshes;
static bool panel_refresh;
static unsigned scan_boundaries;
static uint8_t previous[2][2048*682];
static bool panel_dirty;
static bool live_panel;
// The firmware supplies both straight-alpha RGBA4444 planes. Composite
// OSD6 above OSD7 using black for the unmodelled scene.
static void panel_present(void)
{
    static uint8_t pixels[1024*682*4];
    for(unsigned i=0;i<1024*682;i++) {
        uint16_t fg=lduw_le_p(previous[0]+i*2),bg=lduw_le_p(previous[1]+i*2);
        unsigned a=fg&15,b=bg&15;
        for(unsigned c=0;c<3;c++) {
            unsigned f=(fg>>(4+4*c))&15, g=(bg>>(4+4*c))&15;
            pixels[4*i+c]=((f*a*15+g*b*(15-a))*17+112)/225;
        }
        pixels[4*i+3]=255;
    }
    // Studio begins polling after the first real scanout. The legacy
    // diagnostic input schedule is independent of the visual front end.
    if (ack_fd>=0 && !studio_ready) {
        studio_ready=true;
        timer_mod(key_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+40000000);
    }
    pending_menu=0;
    if (viewfinder_wait) {
        unlink("viewfinder.wait");
        viewfinder_wait=false;
    }
    if (ack_fd>=0 && scanout_at) {
        key_scanout(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    }
    FILE *file=fopen("panel.tmp","wb");
    if (!file) return;
    bool ok=fwrite(pixels,1,sizeof(pixels),file)==sizeof(pixels);
    if (!fclose(file) && ok && !rename("panel.tmp","panel.bgra")) panel_dirty=false;
}
static const unsigned panel_control[]={0x4100,0x5200,0x6100,0x7100};
static void capture_plane(uint64_t physical, uint32_t pitch, uint32_t height);

static void scan_planes(void)
{
    for (unsigned layer=6;layer<=7;layer++) {
        if ((disp[panel_control[layer-4]/4]&3)!=3) continue;
        uint32_t *regs=&disp[layer*0x400];
        // +0x95f74/+0x95fb8 select OSD slots in bits 9:8.
        unsigned slot=(regs[0x214/4]>>8)&3;
        if (slot>=3) continue;
        unsigned index=0x440/4+2*slot;
        if (regs[index+1]!=4) continue;
        capture_plane(0x400000000ULL+regs[index],regs[0x580/4],regs[0x400/4]>>16);
    }
    if (live_panel && panel_dirty) panel_present();
}

// The stock UI selects OSD6 and OSD7 as a pair. Sample the newly
// committed buffers without raising another vblank interrupt. The regular
// scan remains responsible for in-place writes and unpaired updates.
static void panel_committed(void *opaque)
{
    if ((disp[0x5200/4]&3)==3 && !slot6_pending) scan_planes();
}

static void scan_output(void)
{
    // 1002 +0x91410 issues start=1, +0x91720 tests running=3.
    // +0x91840 permits layer configuration only while stopped=2.
    unsigned active=0;
    for (unsigned i=0;i<ARRAY_SIZE(panel_control);i++) {
        uint32_t *reg=&disp[panel_control[i]/4];
        if ((*reg&3)==1) *reg|=2;
        if ((*reg&3)==3) active|=1u<<i;
    }
    if (++scan_boundaries<=4 || scan_boundaries%600==0) {
        fprintf(stderr,"PANEL scan=%u active=%x mask=%x\n",scan_boundaries,
                active,disp[0x5210/4]);
    }
    // IM_DISP_Int_Handler at +0x980c8 expects pending bits, then writes
    // them back to clear. The guest masks bit 16 after its first IRQ.
    if ((disp[0x5210/4]&0x10000) && !(disp[0x5214/4]&0x10000)) {
        disp[0x5214/4]|=0x10000;
        qemu_irq_raise(panel_line);
        if (++refreshes<=12) fprintf(stderr,"PANEL tick\n");
    }
    if (!(active&2)) return; // last boundary when stopping the output
    scan_planes();
    // Retain the existing nominal 60 Hz until a panel clock is measured.
    timer_mod(panel_scan,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+16666667);
}

static void panel_tick(void *opaque)
{
    if (panel_refresh) {
        scan_output();
        return;
    }
    // Output 1: a periodic scan boundary is a hypothesis, not measured timing.
    if (disp[0x4100/4]&1) {
        if (disp[0x5210/4]&0x10000) {
            disp[0x5214/4]|=0x10000;
            qemu_irq_raise(panel_line);
            if (++refreshes<=12) fprintf(stderr,"PANEL tick\n");
        }
        timer_mod(panel_scan,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+16666667);
    }
}
static void panel_init(DeviceState *ic)
{
    live_panel=getenv("FP2_LIVE")!=NULL;
    panel_refresh=getenv("FP2_REFRESH")!=NULL;
    if (panel_refresh)
        for (unsigned i=0;i<ARRAY_SIZE(panel_control);i++)
            disp[panel_control[i]/4]=2;
    panel_line=qdev_get_gpio_in(ic,141-32);
    if (live_panel && panel_refresh && getenv("FP2_MT"))
        osd_commit=timer_new_ns(QEMU_CLOCK_VIRTUAL,panel_committed,NULL);
    panel_scan=timer_new_ns(QEMU_CLOCK_VIRTUAL,panel_tick,NULL);
}
// Virtual DSI sink. Queue the payload until the guest submits a header.
// The line drains on guest time. No synthetic display pixels or input events.
static struct {
    unsigned payload_words;
    unsigned packets;
    unsigned short_payloads;
    int64_t busy_until;
} dsi;

static bool dsi_idle(void)
{
    return qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) >= dsi.busy_until;
}

static void dsi_write(hwaddr reg, uint32_t value)
{
    if (reg == 0xd004 && !(value & 1)) {
        dsi.busy_until=0;
        dsi.payload_words=0;
    } else if (reg == 0xd070) {
        dsi.payload_words++;
    } else if (reg == 0xd06c && (disp[0xd004/4] & 1)) {
        unsigned type=value & 63;
        unsigned length=(value>>8) & 0xffff;
        unsigned payload=(type==0x29 || type==0x39) ? length : 0;
        if (payload > 4*dsi.payload_words) dsi.short_payloads++;
        int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        dsi.busy_until=MAX(now,dsi.busy_until)+(4+payload)*100;
        if (dsi.packets++<256)
            fprintf(stderr,"DSI type=%u bytes=%u fifo=%u\n",type,payload,dsi.payload_words);
        dsi.payload_words=0;
    }
}
static void display_event(hwaddr a, unsigned size, bool iswrite) {
    if(size!=4 || a%4) missing(0x16480000+a,size,iswrite);
    if(disp_count++<32)fprintf(stderr,"DISP %s 0x%04" HWADDR_PRIx "\n",iswrite?"write":"read",a);
}
static uint64_t display_read(void *opaque,hwaddr a,unsigned size){
    display_event(a,size,false);
    if (getenv("FP2_DSI")) {
        if (a==0xd074) return (dsi_idle()?1:0) | (!dsi.payload_words?4:0) | 0x10;
        if (a==0xd0b0 && (disp[0xd004/4]&1) && dsi_idle()) {
            // LP-11 is idle on all four physical data lanes, including
            // inactive lanes during single-lane panel setup.
            const unsigned lanes=4;
            uint32_t state=5;
            for (unsigned i=0;i<lanes;i++) state|=1u<<(4+i*2+(i!=0));
            return state;
        }
    }
    return disp[a/4];
}
static void display_write(void *opaque,hwaddr a,uint64_t val,unsigned size){
    display_event(a,size,true);
    static unsigned changes;
    if (getenv("FP2_FABRIC") && val!=disp[a/4] && changes++<1200) {
        fprintf(stderr,"DSET %05" HWADDR_PRIx " %08x\n",a,(unsigned)val);
    }
    if(getenv("FP2_DSI")) dsi_write(a,val);
    if (panel_scan && a==0x5214) {
        disp[a/4]&=~val;
        if (!(disp[a/4]&0x10000)) {
            qemu_irq_lower(panel_line);
            if (refreshes<=12) fprintf(stderr,"PANEL cleared\n");
        }
        return;
    }
    if (osd_commit && studio_ready) {
        if (a==0x6214) slot6_pending=true;
        if (a==0x7214 && slot6_pending) {
            slot6_pending=false;
            timer_mod(osd_commit,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+250000);
        }
    }
    disp[a/4]=val;
    if (panel_refresh) {
        if (a==0x5210 && !(val&0x10000)) qemu_irq_lower(panel_line);
        if (a==0x5200 && (val&1) && !timer_pending(panel_scan))
            timer_mod(panel_scan,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+16666667);
    } else if (panel_scan && a==0x4100 && (val&1))
        timer_mod(panel_scan,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+16666667);
}
static MemoryRegionOps displayops={.read=display_read,.write=display_write,.endianness=DEVICE_LITTLE_ENDIAN};

// Inspect only active, guest-configured OSD surfaces in the low DDR window.
static void sample_panel(void)
{
    if (!panel_ddr || !getenv("FP2_PANEL")) return;
    uint8_t *ram=memory_region_get_ram_ptr(panel_ddr);
    for (unsigned layer=6;layer<=7;layer++) {
        uint32_t *regs=&disp[layer*0x400];
        unsigned height=regs[0x400/4]>>16;
        unsigned pitch=regs[0x580/4]+regs[0x5c0/4];
        if (!height || height>2160 || !pitch || pitch>12288) continue;
        size_t len=(size_t)pitch*height;
        for (unsigned i=0;i<3;i++) {
            unsigned index=0x440/4+2*i;
            uint64_t offset=regs[index];
            if (regs[index+1]!=4 || offset+len>memory_region_size(panel_ddr)) continue;
            uint8_t seen[256]={0};
            unsigned kinds=0;
            for (size_t pos=0;pos<len;pos++) {
                uint8_t val=ram[offset+pos];
                if (!seen[val]) {seen[val]=1;kinds++;}
            }
            fprintf(stderr,"SURFACE %u %u %x %u %u %u\n",layer,i,(unsigned)offset,pitch,height,kinds);
            if (kinds>1 && getenv("FP2_CAPTURE")) {
                char name[48];
                snprintf(name,sizeof(name),"layer-%u-%u.raw",layer,i);
                FILE *out=fopen(name,"wb");
                if (out) {fwrite(ram+offset,1,len,out);fclose(out);}
            }
        }
    }
}

// Save only changed guest OSD pixels on DMA submission or scanout.
static void capture_plane(uint64_t physical, uint32_t pitch, uint32_t height)
{
    if (!getenv("FP2_FRAMES") || !panel_ddr || (!panel_refresh && !current_cpu)) return;
    static unsigned sequence;
    if ((!live_panel && sequence>=64) || pitch!=3200 || height<682) return;
    for (unsigned layer=6;layer<=7;layer++) {
        uint32_t *regs=&disp[layer*0x400];
        if (regs[0x400/4]!=0x02aa0400 || regs[0x580/4]!=pitch) continue;
        for (unsigned slot=0;slot<3;slot++) {
            unsigned index=0x440/4+slot*2;
            uint64_t base=regs[index];
            if (regs[index+1]!=4 || physical!=0x400000000ULL+base ||
                base+(uint64_t)pitch*682>memory_region_size(panel_ddr)) continue;
            uint8_t *src=(uint8_t*)memory_region_get_ram_ptr(panel_ddr)+base;
            uint8_t *out=previous[layer-6];
            bool changed=false;
            for (int y=0;y<682;y++) {
                if (memcmp(out+y*2048,src+y*pitch,2048)!=0) {
                    memcpy(out+y*2048,src+y*pitch,2048);
                    changed=true;
                }
            }
            if (!changed) return;
            panel_dirty=true;
            if (ack_fd>=0 || sequence>=64) return;
            char name[48];
            snprintf(name,sizeof(name),"frame-%02u-layer-%u.raw",sequence++,layer);
            FILE *file=fopen(name,"wb");
            if (file) {
                if (fwrite(out,1,2048*682,file)==2048*682) {
                    fprintf(stderr,"FRAME %s slot=%u core=%d ns=%" PRId64 "\n",name,slot,
                            current_cpu ? current_cpu->cpu_index : -1,
                            qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
                }
                fclose(file);
            }
            return;
        }
    }
}
