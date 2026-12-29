// SPDX-License-Identifier: GPL-2.0-or-later
#include "hw/irq.h"
// Two memory-to-memory image channels. Handle bounded DDR blits and monochrome fills.
typedef struct {
    uint32_t reg[32];
    qemu_irq irq;
} FP2Copy;
static FP2Copy image_copy[2];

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
    bool clear=(r[5]&1) && !src && !from_pitch && (value==0 || value==0x8080);
    uint64_t bottom=0x400000000ULL, top=bottom+memory_region_size(panel_ddr);
    uint64_t to_span=(uint64_t)to_pitch*(height-1)+width;
    uint64_t from_span=(uint64_t)from_pitch*(height-1)+width;
    if (!height || !width || to_pitch<width || to_span>0x2000000 ||
        dst<bottom || dst>top-to_span ||
        (!clear && ((r[5]&1) || from_pitch<width || from_span>0x2000000 ||
                    src<bottom || src>top-from_span))) {
        fprintf(stderr,"IDMAC_GEOMETRY %u %u %u %u %" PRIx64 " %" PRIx64 " %x %x\n",
                from_pitch,height,to_pitch,width,src,dst,r[5],r[6]);
        missing(0x164d0010+0x80*(channel-image_copy),4,true);
    }
    uint8_t *ddr=memory_region_get_ram_ptr(panel_ddr);
    for (unsigned y=0;y<height;y++) {
        uint8_t *out=ddr+(dst-bottom)+(uint64_t)y*to_pitch;
        if (clear) memset(out,value&255,width);
        else memmove(out,ddr+(src-bottom)+(uint64_t)y*from_pitch,width);
    }
    memory_region_set_dirty(panel_ddr,dst-bottom,to_span);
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
    MemoryRegion *region=g_new0(MemoryRegion,1);
    for(int i=0;i<2;i++)image_copy[i].irq=qdev_get_gpio_in(ic,169+i-32);
    memory_region_init_io(region,NULL,&copy_ops,NULL,"image-copy",0x100);
    memory_region_add_subregion(get_system_memory(),0x164d0000,region);
}
