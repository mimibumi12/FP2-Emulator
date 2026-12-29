// SPDX-License-Identifier: GPL-2.0-or-later
// The 1002 JPEG engine accepts the selected stream, including separately
// addressed thumbnails. No filename or camera UI event enters this decoder.
#include <CoreGraphics/CoreGraphics.h>
#include <ImageIO/ImageIO.h>

static QEMUTimer *jpeg_timer;

// Walk the main baseline stream without stopping at the APP1 thumbnail.
static size_t jpeg_stream_size(const uint8_t *p, size_t n, unsigned *w, unsigned *h)
{
    if (n<4 || p[0]!=0xff || p[1]!=0xd8) return 0;
    size_t pos=2;
    while (pos+4<=n && p[pos]==0xff) {
        unsigned marker=p[pos+1];
        pos+=2;
        unsigned len=lduw_be_p(p+pos);
        if (len<2 || len>n-pos) return 0;
        if (marker==0xc0 && len>=8) {
            *h=lduw_be_p(p+pos+3);
            *w=lduw_be_p(p+pos+5);
            if (!*h || !*w || (*w&1) || *w>16384 || *h>16384 ||
                (uint64_t)*w * *h>64000000) return 0;
        }
        pos+=len;
        if (marker==0xda && *w && *h) {
            const uint8_t *end=memmem(p+pos,n-pos,"\xff\xd9",2);
            return end ? (size_t)(end-p)+2 : 0;
        }
    }
    return 0;
}

static bool jpeg_decode(uint8_t *regs)
{
    // 1002 +0x9d6bc programs the stream and both outputs in 16-byte units.
    const uint64_t base=0x400000000ULL;
    uint64_t input=((uint64_t)ldl_le_p(regs+0x440)<<4)-base;
    uint64_t yoff=((uint64_t)ldl_le_p(regs+0x430)<<4)-base;
    uint64_t coff=((uint64_t)ldl_le_p(regs+0x434)<<4)-base;
    uint64_t size=memory_region_size(panel_ddr);
    uint8_t *ram=memory_region_get_ram_ptr(panel_ddr);
    unsigned w=0,h=0;
    memset(&jpeg_last,0,sizeof(jpeg_last));
    if (input>=size) return false;
    // The MOV cover at +0x376 was submitted at +0x370. The engine
    // starts at the SOI within its first 16-byte DMA word.
    for (unsigned n=0;n<15 && input+2<=size && lduw_be_p(ram+input)!=0xffd8;n++)
        input++;
    size_t len=jpeg_stream_size(ram+input,MIN(size-input,32ULL<<20),&w,&h);
    // RSZ receives NV16 with equal luma/chroma row offsets when zooming.
    unsigned stride=ROUND_UP(w,64);
    uint64_t span=(uint64_t)stride*h;
    if (!len || span>size || yoff>size-span || coff>size-span ||
        (yoff<coff+span && coff<yoff+span)) return false;
    CFDataRef data=CFDataCreate(NULL,ram+input,len);
    if (!data) return false;
    CGImageSourceRef src=CGImageSourceCreateWithData(data,NULL);
    CFRelease(data);
    if (!src) return false;
    CGImageRef image=CGImageSourceCreateImageAtIndex(src,0,NULL);
    CFRelease(src);
    if (!image || CGImageGetWidth(image)!=w || CGImageGetHeight(image)!=h) {
        if (image) CGImageRelease(image);
        return false;
    }
    CGColorSpaceRef space=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef ctx=CGBitmapContextCreate(NULL,w,h,8,4*w,space,
        kCGImageAlphaNoneSkipLast|kCGBitmapByteOrder32Big);
    CGColorSpaceRelease(space);
    if (!ctx) {
        CGImageRelease(image);
        return false;
    }
    CGContextDrawImage(ctx,CGRectMake(0,0,w,h),image);
    CGImageRelease(image);
    const uint8_t *in=CGBitmapContextGetData(ctx);
    // Full-range JPEG YCbCr, averaging chroma over each horizontal pair.
    for (unsigned row=0;row<h;row++) {
        uint8_t *y=ram+yoff+row*stride, *c=ram+coff+row*stride;
        for (unsigned x=0;x<w;x+=2,in+=8) {
            y[x]=(77*in[0]+150*in[1]+29*in[2]+128)>>8;
            y[x+1]=(77*in[4]+150*in[5]+29*in[6]+128)>>8;
            int r=in[0]+in[4],g=in[1]+in[5],b=in[2]+in[6];
            c[x]=MIN(255,128+((-43*r-85*g+128*b+256)>>9));
            c[x+1]=MIN(255,128+((128*r-107*g-21*b+256)>>9));
        }
    }
    CGContextRelease(ctx);
    memory_region_set_dirty(panel_ddr,yoff,span);
    memory_region_set_dirty(panel_ddr,coff,span);
    jpeg_last.y=base+yoff;
    jpeg_last.c=base+coff;
    jpeg_last.pitch=stride;
    jpeg_last.w=w;
    jpeg_last.h=h;
    return true;
}

static void jpeg_done(void *opaque)
{
    FP2Bank *bank=opaque;
    uint8_t *b=bank->bytes;
    bool decoded=jpeg_decode(b);
    // +0x74baa8 selects IRQ 152. +0x9d960 checks stream completion,
    // frame status at +0x2c and both DMA completions at +0x480.
    stl_le_p(b+4,0);
    stl_le_p(b+0x400,ldl_le_p(b+0x400)&~0xc000u);
    stl_le_p(b+0x404,ldl_le_p(b+0x404)&~0xc000u);
    stl_le_p(b+0x480,decoded ? 0x0c00c000 : 0x0900c000);
    stl_le_p(b+0x2c,decoded ? 0x80000000 : 0x400);
    qemu_irq_raise(bank->irq);
}

static void jpeg_write(FP2Bank *bank, hwaddr offset, uint64_t *value)
{
    uint8_t *b=bank->bytes;
    if (offset==0x404 && (*value&0xc000)==0x4000 &&
        (ldl_le_p(b)&8) && (ldl_le_p(b+4)&1)) {
        // Estimated transaction time. Deliver completion outside the
        // issuing write so the stock interrupt handler can acknowledge it.
        timer_mod(jpeg_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+5000000);
    } else if (offset==0x480) {
        *value=ldl_le_p(b+0x480)&~(uint32_t)*value;
        qemu_irq_lower(bank->irq);
    } else if (offset==4 && (*value&0x80000000)) {
        timer_del(jpeg_timer);
        qemu_irq_lower(bank->irq);
        stl_le_p(b+0x480,0);
        *value=0;
    }
}
