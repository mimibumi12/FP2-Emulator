// SPDX-License-Identifier: GPL-2.0-or-later
// FP2 1.01 update board: IM_RAW decoder at 0x16450000. The stock 1002
// loader (0x203fd0) issues one request per plane of its 3004 icon stream.
// Only model the observed 8-bit differential codebook and translation LUT.
static FP2Bank *im_raw_bank;
static qemu_irq im_raw_irq;
static QEMUTimer *im_raw_timer;

static inline unsigned im_raw_bit(const uint8_t *src, size_t i)
{
    return (src[i>>3] >> (7-(i&7))) & 1;
}

// Same bitstream as icon-decode.c: reset the predictor at each plane.
// The guest programs the LUT at +0x100 and the code lengths at +0xa0.
static bool im_raw_decode(const uint8_t *r, const uint8_t *src, size_t length,
                          uint8_t *out, size_t pixels)
{
    static const unsigned widths[]={0,4,3,2,1,5,6,7,8};
    size_t pos=0, bits=length*8;
    uint8_t value=0;
    for (unsigned i=0;i<G_N_ELEMENTS(widths);i++) {
        unsigned n=lduw_le_p(r+0xa0+2*i);
        if (n!=widths[i]+1 || lduw_le_p(r+0x80+2*i)!=(0x10000u>>n)) {
            return false;
        }
    }
    for (size_t i=0;i<pixels;i++) {
        unsigned zeros=0;
        while (pos<bits && !im_raw_bit(src,pos)) { zeros++; pos++; }
        if (pos==bits || zeros>=G_N_ELEMENTS(widths)) return false;
        pos++;
        unsigned n=widths[zeros];
        if (pos+n>bits) return false;
        int delta=0;
        for (unsigned j=0;j<n;j++) delta=(delta<<1)|im_raw_bit(src,pos++);
        if (n && delta<(1<<(n-1))) delta-=(1<<n)-1;
        value=(uint8_t)(value+delta);
        out[i]=r[0x100+value];
    }
    if (bits-pos>=256) return false;
    while (pos<bits) if (!im_raw_bit(src,pos++)) return false;
    return true;
}

static struct {
    uint64_t next_src, next_dst;
    unsigned plane;
    unsigned length[3];
} im_raw_job;

static void im_raw_line(uint8_t *r)
{
    qemu_set_irq(im_raw_irq,(ldl_le_p(r+12)&ldl_le_p(r+0x40)&0x31)!=0);
}

static bool im_raw_transfer(uint8_t *r)
{
    const uint64_t base=0x400000000ULL;
    uint64_t src=ldq_le_p(r+0x50)&0xfffffffffULL;
    uint64_t dst=ldq_le_p(r+0x58)&0xfffffffffULL;
    // The update path may supply 32-bit image-bus offsets; the ARM
    // mapping also exposes the same DDR at 0x4_00000000.
    if (src<=UINT32_MAX) src+=base;
    if (dst<=UINT32_MAX) dst+=base;
    unsigned pixels=ldl_le_p(r+0x4c)&0xffffff;
    uint64_t limit=panel_ddr ? base+memory_region_size(panel_ddr) : 0;
    fprintf(stderr,"IM_RAW DMA src=%" PRIx64 " dst=%" PRIx64 " out=%x ctrl=%x\n",
            src,dst,pixels,ldl_le_p(r+4));
    if (src<base+512 || src>=limit || dst<base || dst>=limit ||
        !pixels || pixels>limit-dst || !(ldl_le_p(r+4)&0x10)) return false;
    uint8_t *ram=memory_region_get_ram_ptr(panel_ddr);
    const uint8_t *input=ram+(src-base);
    if (!im_raw_job.plane) {
        // The register specifies expanded bytes only. Bound input using
        // the in-memory header consumed by this same firmware call.
        const uint8_t *header=input-512;
        if (ldl_le_p(header)!=0x2880000 || ldl_le_p(header+4)!=3 ||
            ldl_le_p(header+8)!=0xf00000) return false;
        for (unsigned i=0;i<3;i++) {
            unsigned n=ldl_le_p(header+12+4*i);
            if (!n || n>0xf00000 || (n&31)) return false;
            im_raw_job.length[i]=n;
        }
    } else if (src!=im_raw_job.next_src || dst!=im_raw_job.next_dst) {
        return false;
    }
    unsigned length=im_raw_job.length[im_raw_job.plane];
    if (pixels!=(im_raw_job.plane==2 ? 0xa80000 : 0xf00000) ||
        length>limit-src || (src<dst+pixels && dst<src+length)) return false;
    g_autofree uint8_t *result=g_malloc(pixels);
    if (!im_raw_decode(r,input,length,result,pixels)) return false;
    memcpy(ram+(dst-base),result,pixels);
    memory_region_set_dirty(panel_ddr,dst-base,pixels);
    fprintf(stderr,"IM_RAW plane=%u input=%u output=%u\n",im_raw_job.plane,length,pixels);
    im_raw_job.next_src=src+length;
    im_raw_job.next_dst=dst+pixels;
    im_raw_job.plane=(im_raw_job.plane+1)%3;
    return true;
}

static void im_raw_finish(void *opaque)
{
    uint8_t *r=opaque;
    bool ok=im_raw_transfer(r);
    if (!ok) {
        im_raw_job.plane=0;
        fprintf(stderr,"IM_RAW unsupported or invalid transfer, no DDR output\n");
    }
    // 1002 0xc9220 reads the enabled pending bits then acknowledges W1C.
    // Bit 0 posts normal completion; bit 4 posts an error, never success.
    stl_le_p(r+4,(ldl_le_p(r+4)&~3u)|2);
    stl_le_p(r+12,ldl_le_p(r+12)|(ok?1:0x10));
    im_raw_line(r);
}

static void im_raw_init(DeviceState *ic,FP2Bank *out)
{
    im_raw_bank=out;
    im_raw_irq=qdev_get_gpio_in(ic,167-32);
    uint8_t *r=out->bytes+0x50000;
    im_raw_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,im_raw_finish,r);
    stl_le_p(r+4,2);
}

static bool im_raw_write(FP2Bank *bank,hwaddr offset,uint64_t value,unsigned size)
{
    if (!im_raw_bank || bank!=im_raw_bank || size!=4) return false;
    uint8_t *r=bank->bytes+0x50000;
    switch (offset) {
    case 0x50004:
        if ((value&3)==1 && (value&0x400)) {
            // Virtual delay only; pixels are committed before signalling.
            value|=2;
            timer_mod(im_raw_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+1000000);
        } else if (!(value&3)) {
            value|=2;
            timer_del(im_raw_timer);
            im_raw_job.plane=0;
        }
        stl_le_p(r+4,value);
        return true;
    case 0x5000c:
        stl_le_p(r+12,ldl_le_p(r+12)&~(uint32_t)value);
        break;
    case 0x50040:
        stl_le_p(r+0x40,value);
        break;
    default:
        return false;
    }
    im_raw_line(r);
    return true;
}
