// SPDX-License-Identifier: GPL-2.0-or-later
// M20V resize and preceding image stage.
// 1002: 0xc9570 / 0xc9630 require idle=2. 0x3622c0 selects outputs.
// IRQ 171 handler 0xcb450 and IRQ 172 handler 0x8fb70 use W1C.
static FP2Bank *rsz_bank;
static qemu_irq rsz_irq, rsz_front_irq;
static QEMUTimer *rsz_timer[3], *rsz_front_timer;
static unsigned rsz_reports;

static void rsz_lines(void)
{
    uint8_t *b=rsz_bank->bytes;
    unsigned pending=0;
    for (unsigned i=0;i<8;i++) {
        uint8_t *r=b+(i<3 ? 0x21000+256*i : 0x22000+256*(i-3));
        pending|=ldl_le_p(r+0x18)&ldl_le_p(r+0x1c);
    }
    qemu_set_irq(rsz_irq,pending!=0);
    qemu_set_irq(rsz_front_irq,(ldl_le_p(b+12)&ldl_le_p(b+16)&0x111)!=0);
}

// 1002 PLY_CHD configures IM_RSZ_In_Ctrl, Core_Ctrl and Out_SetAddr.
// Only the observed JPEG NV16 -> display NV12 route is modelled. The
// polyphase filter coefficients are unknown; interpolate in sample space.
static inline unsigned rsz_lerp(unsigned a, unsigned b, unsigned t)
{
    return (a*(256-t)+b*t+128)>>8;
}

static inline uint8_t rsz_sample(const uint8_t *top, const uint8_t *bottom,
                                 unsigned x, unsigned right, unsigned u, unsigned v)
{
    return rsz_lerp(rsz_lerp(top[x],top[right],u),
                    rsz_lerp(bottom[x],bottom[right],u),v);
}

static void rsz_jpeg(uint8_t *src, uint8_t *out, uint8_t *core)
{
    if (!panel_ddr || !jpeg_last.pitch || ldl_le_p(src+0x10)!=1 ||
        ldl_le_p(out+0x10)!=0x111 || ldl_le_p(src+0x38)!=jpeg_last.pitch ||
        ldl_le_p(src+0x3c)!=jpeg_last.pitch) return;
    uint64_t sy=ldq_le_p(src+0x20), sc=ldq_le_p(src+0x28);
    unsigned stride=jpeg_last.pitch;
    // Vertical panning advances *both* input addresses by whole NV16 rows.
    if (sy<jpeg_last.y || sc<jpeg_last.c || sy-jpeg_last.y!=sc-jpeg_last.c ||
        (sy-jpeg_last.y)%stride || (sy-jpeg_last.y)/stride>=jpeg_last.h) return;
    unsigned rows=jpeg_last.h-(sy-jpeg_last.y)/stride;
    unsigned cols=jpeg_last.w;
    uint64_t dy=ldq_le_p(out+0x20), dc=ldq_le_p(out+0x28);
    unsigned pitch=ldl_le_p(out+0x38);
    unsigned width=ldl_le_p(core+0x2c), height=ldl_le_p(core+0x30);
    if (!width || !height || width>pitch || pitch>1600 || height>1068 ||
        pitch!=ldl_le_p(out+0x3c) || ((width|height|pitch)&1) ||
        cols<2 || cols>stride || (cols&1)) return;

    const uint64_t base=0x400000000ULL, end=base+memory_region_size(panel_ddr);
    uint64_t span=(uint64_t)stride*rows;
    uint64_t yw=pitch*(height-1)+width, cw=pitch*(height/2-1)+width;
    if (span>end-base || sy<base || sy>end-span || sc<base || sc>end-span ||
        dy<base || dy>end-yw || dc<base || dc>end-cw || dy+yw>dc ||
        (dy<MAX(sy,sc)+span && dc+cw>MIN(sy,sc))) return;

    // Registers +8/+c specify the first sample. +10/+14 are Q14 steps;
    // +20 selects divide-by-two for 1600 and divide-by-four for the
    // 796 x 530 detail-page preview (0x4d2f * 4 * 796 ~= 3840 << 14).
    uint32_t prescale=ldl_le_p(core+0x20);
    uint32_t x0=ldl_le_p(core+8), y0=ldl_le_p(core+12);
    uint32_t sx=ldl_le_p(core+16), sy_step=ldl_le_p(core+20);
    if (prescale>2 || !sx || !sy_step || sx>0xffff || sy_step>0xffff ||
        x0>=(uint64_t)cols*16384 || y0>=(uint64_t)rows*16384) return;
    sx<<=prescale;
    sy_step<<=prescale;
    uint8_t *ram=memory_region_get_ram_ptr(panel_ddr);
    for (unsigned chroma=0;chroma<=1;chroma++) {
        const uint8_t *input=ram+((chroma?sc:sy)-base);
        uint8_t *output=ram+((chroma?dc:dy)-base);
        unsigned group=1+chroma;
        for (unsigned y=0;y<height;y+=group) {
            unsigned fy=y0+y*sy_step+(chroma?sy_step/2:0);
            unsigned row=MIN(fy>>14,rows-1);
            const uint8_t *a=input+(size_t)row*stride;
            const uint8_t *b=row+1<rows?a+stride:a;
            unsigned v=(fy>>6)&255;
            for (unsigned x=0;x<width;x+=group) {
                unsigned fx=x0+x*sx;
                unsigned left=MIN((fx>>14)&~chroma,cols-group);
                unsigned right=MIN(left+group,cols-group);
                unsigned u=(fx>>(6+chroma))&255;
                output[x]=rsz_sample(a,b,left,right,u,v);
                if (chroma) output[x+1]=rsz_sample(a,b,left+1,right+1,u,v);
            }
            output+=pitch;
        }
    }
    memory_region_set_dirty(panel_ddr,dy-base,yw);
    memory_region_set_dirty(panel_ddr,dc-base,cw);
    playback_revision++;
}

static void rsz_complete(void *opaque)
{
    unsigned ch=GPOINTER_TO_UINT(opaque);
    uint8_t *b=rsz_bank->bytes;
    uint8_t *src=b+0x21000+ch*256;
    uint32_t ctrl=ldl_le_p(src+4);
    unsigned routes=(ctrl>>8)&31;
    if ((ctrl&3)!=1 || !routes) return;
    stl_le_p(src+4,(ctrl&~3u)|2);
    // +0x7654d8 maps the two source events to +0x3448d0.
    stl_le_p(src+0x1c,ldl_le_p(src+0x1c)|(ldl_le_p(src+0x18)&0x11));
    for (unsigned i=0;i<5;i++) {
        if (!(routes&(1u<<i))) continue;
        uint8_t *out=b+0x22000+i*256;
        rsz_jpeg(src,out,b+0x23000+i*256);
        uint32_t mask=ldl_le_p(out+0x18);
        if (rsz_reports++<24)
            fprintf(stderr,"RSZ ch=%u dst=%u en=%x src=%x\n",ch,i,mask,ldl_le_p(src+0x18));
        // Output bit 12 supplies the line event consumed at 1002
        // +0x344a2c. Without it +0x3fe8d8 times out once per queued
        // frame before playback or the QR scanner can open.
        stl_le_p(out+0x1c,ldl_le_p(out+0x1c)|(mask&0x101001));
    }
    rsz_lines();
}

static void rsz_front_complete(void *opaque)
{
    uint8_t *b=rsz_bank->bytes;
    if ((ldl_le_p(b+8)&3)!=1) return;
    stl_le_p(b+8,(ldl_le_p(b+8)&~3u)|2);
    stl_le_p(b+16,ldl_le_p(b+16)|(ldl_le_p(b+12)&1));
    rsz_lines();
}

static void rsz_init(DeviceState *ic,FP2Bank *out)
{
    rsz_bank=out;
    rsz_irq=qdev_get_gpio_in(ic,171-32);
    rsz_front_irq=qdev_get_gpio_in(ic,172-32);
    rsz_front_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,rsz_front_complete,NULL);
    for (unsigned i=0;i<3;i++) {
        rsz_timer[i]=timer_new_ns(QEMU_CLOCK_VIRTUAL,rsz_complete,GUINT_TO_POINTER(i));
        stl_le_p(out->bytes+0x21004+256*i,2);
    }
    for (unsigned i=0;i<5;i++) stl_le_p(out->bytes+0x22004+256*i,2);
    stl_le_p(out->bytes+8,2);
}

static bool rsz_write(FP2Bank *bank,hwaddr offset,uint64_t value,unsigned size)
{
    if (!rsz_bank || bank!=rsz_bank || size!=4) return false;
    uint8_t *r=bank->bytes+offset;
    unsigned reg=offset&255;
    bool input=offset>=0x21000 && offset<0x21300;
    bool output=offset>=0x22000 && offset<0x22500;
    if ((input || output) && reg==4) {
        unsigned command=value&3;
        if (input) {
            unsigned ch=(offset-0x21000)>>8;
            // Streamed LV_POST route: both outputs wait for the
            // upstream AKICK instead of racing its configuration.
            if (ch==0 && value==0x601 && getenv("FP2_LIVE")) {
                timer_del(rsz_timer[ch]);
            } else if (command==1 && (value&0x1f00)) {
                // Estimated latency. Playback pixels are committed before the IRQ.
                timer_mod(rsz_timer[ch],qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+1000000);
            } else timer_del(rsz_timer[ch]);
        }
        if (!command) value|=2;
    } else if (offset==8) {
        if ((value&3)==1)
            timer_mod(rsz_front_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+500000);
        else timer_del(rsz_front_timer);
        if (!(value&3)) value|=2;
    } else if (offset==16 || ((input||output) && reg==0x1c)) {
        value=ldl_le_p(r)&~(uint32_t)value;
    } else if (offset!=12 && !((input||output) && reg==0x18)) {
        return false;
    }
    stl_le_p(r,value);
    rsz_lines();
    return true;
}
