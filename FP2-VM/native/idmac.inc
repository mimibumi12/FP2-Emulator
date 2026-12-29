// SPDX-License-Identifier: GPL-2.0-or-later
#include "hw/irq.h"
// Two memory-to-memory image channels. Handle bounded DDR blits and monochrome fills.
typedef struct {
    uint32_t reg[32];
    qemu_irq irq;
} FP2Copy;
static FP2Copy image_copy[2];
// 1002 uses a second working buffer when leaving playback. Model
// the observed 0x5e03a5700 and 0x5e0617780 destinations within a
// bounded high DDR window. Each side must fit entirely in its own bank.
#define PLAYBACK_BASE 0x5e0000000ULL
static MemoryRegion playback_ddr;

static MemoryRegion *idma_window(uint64_t addr, uint64_t *base)
{
    if (addr>=PLAYBACK_BASE) {
        *base=PLAYBACK_BASE;
        return &playback_ddr;
    }
    *base=0x400000000ULL;
    return panel_ddr;
}

static void copy_irq(FP2Copy *channel)
{
    qemu_set_irq(channel->irq,(channel->reg[1] & channel->reg[2] & 0x11)!=0);
}

static void copy_start(FP2Copy *channel)
{
    uint32_t *r=channel->reg;
    uint64_t src=r[12]|((uint64_t)r[13]<<32);
    uint64_t dst=r[14]|((uint64_t)r[15]<<32);
    uint32_t width=r[9], height=r[10];
    uint32_t from_pitch=r[7], to_pitch=r[8];
    unsigned value=r[6] & 0xffffff;
    // The playback index also fills grey thumbnail tiles (e.g. 0x4444).
    bool clear=(r[5]&1) && !src && !from_pitch && (value&255)==((value>>8)&255);
    uint64_t from_base, to_base;
    MemoryRegion *from=idma_window(src,&from_base);
    MemoryRegion *to=idma_window(dst,&to_base);
    uint64_t to_span=(uint64_t)to_pitch*(height-1)+width;
    uint64_t from_span=(uint64_t)from_pitch*(height-1)+width;
    if (!height || !width || to_pitch<width || to_span>0x2000000 ||
        dst<to_base || dst>to_base+memory_region_size(to)-to_span ||
        (!clear && ((r[5]&1) || from_pitch<width || from_span>0x2000000 ||
                    src<from_base || src>from_base+memory_region_size(from)-from_span))) {
        fprintf(stderr,"IDMAC_GEOMETRY %u %u %u %u %" PRIx64 " %" PRIx64 " %x %x\n",
                from_pitch,height,to_pitch,width,src,dst,r[5],r[6]);
        missing(0x164d0010+0x80*(channel-image_copy),4,true);
    }
    uint8_t *in_ddr=memory_region_get_ram_ptr(from);
    uint8_t *out_ddr=memory_region_get_ram_ptr(to);
    for (unsigned y=0;y<height;y++) {
        uint8_t *out=out_ddr+(dst-to_base)+(uint64_t)y*to_pitch;
        if (clear) memset(out,value&255,width);
        else memmove(out,in_ddr+(src-from_base)+(uint64_t)y*from_pitch,width);
    }
    memory_region_set_dirty(to,dst-to_base,to_span);
    // Index pages are assembled by firmware-directed DMA tile blits.
    if (to==panel_ddr && to_pitch<=1600) playback_revision++;
    capture_plane(dst,to_pitch,height);
    static unsigned logged;
    if (logged++<40) {
        fprintf(stderr,"COPY %td %u %u %" PRIx64 " %" PRIx64 "\n",
                channel-image_copy,width,height,src,dst);
    }
    r[4]&=~3U;
    r[2]|=1;
    copy_irq(channel);
}
static uint64_t idma_read(void *opaque,hwaddr a,unsigned size)
{
    FP2Copy *ch=&image_copy[a/128];
    return ldn_le_p((uint8_t *)ch->reg+(a%128),size);
}
static void idma_write(void *opaque,hwaddr a,uint64_t val,unsigned size)
{
    FP2Copy *ch=&image_copy[a/128];
    unsigned offset=a%128;
    if (offset==8 && size==4) {
        ch->reg[2]&=~(uint32_t)val;
    } else {
        stn_le_p((uint8_t *)ch->reg+offset,size,val);
    }
    if (offset==0 && (val&1)) memset(ch->reg,0,sizeof(ch->reg));
    if (offset<=8) copy_irq(ch);
    if (offset==0x10 && (val&3)==1) copy_start(ch);
}
static const MemoryRegionOps copy_ops={
    .read=idma_read,.write=idma_write,.endianness=DEVICE_LITTLE_ENDIAN,
    .valid={.min_access_size=4,.max_access_size=8},
    .impl={.min_access_size=4,.max_access_size=8},
};
static void register_idma(DeviceState *ic)
{
    memory_region_init_ram(&playback_ddr,NULL,"playback-ddr",0x2000000,&error_fatal);
    memory_region_add_subregion(get_system_memory(),PLAYBACK_BASE,&playback_ddr);
    MemoryRegion *region=g_new0(MemoryRegion,1);
    for(int i=0;i<2;i++)image_copy[i].irq=qdev_get_gpio_in(ic,169+i-32);
    memory_region_init_io(region,NULL,&copy_ops,NULL,"image-copy",0x100);
    memory_region_add_subregion(get_system_memory(),0x164d0000,region);
}
