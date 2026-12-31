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
// Studio may supply a display-referred, static picture under both original
// straight-alpha RGBA4444 planes. Keep the diagnostic black scanout intact.
static uint8_t scene[1024*682*4];
static bool scene_loaded, scene_visible, scene_changed;
static uint8_t optical_input[sizeof(scene)];
// Preserve the projected plate before the preview blur. Focus sensors
// integrate at their own cadence, not the 25 Hz display refresh.
static uint8_t focus_plate[sizeof(scene)];
#include "phase.inc"
static unsigned scene_step, scene_top, scene_end, scene_dx;
static uint8_t scaled_scene[sizeof(scene)];
static uint8_t playback[sizeof(scene)];
static bool playing, playback_loaded;
static uint32_t last_y,last_c;

// Output 1 selects a pair of NV12 addresses. Read only the measured
// active window. Firmware does the layout, clipping and OSD separately.
static void scan_playback(void)
{
    static unsigned revision;
    unsigned slot=(disp[0x4260/4]>>8)&3;
    uint32_t *addr=&disp[0x4210/4+2*slot];
    uint64_t y=addr[0], c=addr[8], size=memory_region_size(panel_ddr);
    if (addr[1]!=4 || addr[9]!=4 || disp[0x4208/4]!=0x04280640 ||
        disp[0x4250/4]!=1600 || disp[0x4254/4]!=1600 ||
        y+1600*1064>size || c+1600*532>size) {
        if (playback_loaded) scene_changed=true;
        playback_loaded=false;
        return;
    }
    if (playback_loaded && last_y==y && last_c==c && revision==playback_revision) return;
    last_y=y;
    last_c=c;
    revision=playback_revision;
    const uint8_t *ram=memory_region_get_ram_ptr(panel_ddr);
    for (unsigned row=0;row<682;row++) {
        unsigned iy=(2*row+1)*1064/(2*682);
        const uint8_t *luma=ram+y+iy*1600, *uv=ram+c+(iy/2)*1600;
        uint8_t *out=playback+row*4096;
        for (unsigned x=0;x<1024;x++,out+=4) {
            unsigned ix=(2*x+1)*1600/2048;
            int v=uv[ix|1]-128, u=uv[ix&~1]-128, l=luma[ix];
            out[0]=CLAMP(l+((454*u+128)>>8),0,255);
            out[1]=CLAMP(l-((88*u+183*v+128)>>8),0,255);
            out[2]=CLAMP(l+((359*v+128)>>8),0,255);
        }
    }
    playback_loaded=scene_changed=true;
}

static bool load_bgra(const char *name, uint8_t *frame)
{
    int fd=open(name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0) return false;
    struct stat st;
    bool ok=!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size==sizeof(scene) &&
            read(fd,frame,sizeof(scene))==sizeof(scene);
    close(fd);
    return ok;
}

// 1002 programs RSZ output 2 in Q14 and crops it with DISP output 1.
// Resample only the Studio input. The two OSD layers have their own pitch
// and coordinates. A centered mapping preserves the 3:2 optical center.
static void scale_scene(void)
{
    memset(scaled_scene,0,sizeof(scaled_scene));
    // For a narrow RSZ output, the full source is sampled along X.
    // DISP centers it on a wider scanout. Keep OSD coordinates untouched.
    if (scene_dx) {
        unsigned width=(1024*16384+scene_dx/2)/scene_dx;
        unsigned left=(1024-width)/2;
        for (unsigned y=scene_top;y<scene_end;y++) {
            const uint8_t *src=scene+4096*y;
            uint8_t *dst=scaled_scene+4096*y+left*4;
            for (unsigned x=0;x<width;x++,dst+=4) {
                unsigned q=((2*x+1)*scene_dx-16384)/2;
                unsigned i=MIN(q>>14,1023u), j=MIN(i+1,1023u);
                for (unsigned c=0;c<4;c++)
                    dst[c]=rsz_lerp(src[4*i+c],src[4*j+c],(q>>6)&255);
            }
        }
        return;
    }
    for (unsigned y=scene_top;y<scene_end;y++) {
        int q=((int)y*2-681)*(int)scene_step/2+681*8192;
        q=CLAMP(q,0,681*16384);
        unsigned row=q>>14, weight=(q>>6)&255;
        const uint8_t *a=scene+4096*row, *b=row<681?a+4096:a;
        uint8_t *dst=scaled_scene+4096*y;
        for (unsigned x=0;x<4096;x++)
            dst[x]=rsz_lerp(a[x],b[x],weight);
    }
}

static unsigned scene_geometry(const uint8_t *attr, bool cine)
{
    unsigned step=0, dx=0, top=cine?53:0, end=682-top;
    uint32_t setting=ldl_le_p(attr+0x2db4);
    // The 1.01 test program adds one selectable ratio. The setting
    // alone never selects a scale: accept only actual RSZ/DISP writes.
    bool enabled=setting && setting<=9;
    if (enabled && rsz_bank) {
        const uint8_t *core=rsz_bank->bytes+0x23200;
        unsigned dy=ldl_le_p(core+0x14);
        uint32_t window=disp[0x4208/4], origin=disp[0x42c4/4];
        unsigned rows=window>>16, first=origin>>16;
        // A step below unity consumes fewer input lines per output row.
        // Require a centered input window so an incomplete reconfiguration
        // cannot be mistaken for a vertical de-squeeze.
        bool scale=dy>0x4000 && dy<=0x8000;
        if (dy>=0x2000 && dy<0x4000) {
            unsigned height=ldl_le_p(core+0x30);
            unsigned start=ldl_le_p(core+0x0c);
            scale=height>=rows && height<=1068 &&
                  start==0x8000+(1067*0x4000-(height-1)*dy)/2;
        }
        unsigned sx=ldl_le_p(core+0x10), w=window&65535, x=origin&65535;
        // Require the reciprocal Q14 step, full-height raster, centered
        // X sample phase and a matching DISP window before switching axes.
        bool narrow=w>=800 && w<1600 && 2*x+w==1600 &&
                    sx==(1600*16384+w/2)/w && dy==0x4000 &&
                    ldl_le_p(core+0x2c)==w && ldl_le_p(core+0x30)==1068 &&
                    ldl_le_p(core+0x08)==0x8000+(1599*0x4000-(w-1)*sx)/2 &&
                    ldl_le_p(core+0x0c)==0;
        if (narrow && disp[0x42c0/4]==0x04280640 && rows && 2*first+rows==1064) {
            dx=sx;
            step=(w*16384+800)/1600;
            top=(first*682+532)/1064;
            end=682-top;
        } else if (sx==0x4000 && scale &&
            ldl_le_p(core+0x2c)==1600 && disp[0x42c0/4]==0x04280640 &&
            (window&65535)==1600 && !(origin&65535) && rows && first+rows<=1064) {
            step=dy;
            top=(first*682+532)/1064;
            end=((first+rows)*682+532)/1064;
        }
    }
    // Reprogramming the sensor temporarily resets the scaler to unity.
    // Keep the latched picture until the enabled scaler has a valid window.
    if (!step && enabled && scene_step) return scene_step;
    if (step!=scene_step || top!=scene_top || end!=scene_end || dx!=scene_dx) {
        scene_dx=dx;
        scene_step=step;
        scene_top=top;
        scene_end=end;
        if (scene_loaded) {
            if (step) scale_scene();
            scene_changed=true;
        }
    }
    return step;
}

// The supplied test image spans the 18 mm field of view. A rectilinear
// virtual lens changes both the incoming still signal and the finder.
// Work before the camera's RSZ and OSD, never on playback or the LCD.
static void optical_project(unsigned focal)
{
    if (focal==180) {
        memcpy(focus_plate,optical_input,sizeof(scene));
        return;
    }
    unsigned X[1024];
    for (int x=0;x<1024;x++) {
        X[x]=1023*128+(2*x-1023)*180*128/(int)focal;
    }
    for (int y=0;y<682;y++) {
        unsigned Y=681*128+(2*y-681)*180*128/(int)focal;
        const uint8_t *a=optical_input+(Y>>8)*4096;
        const uint8_t *b=a+4096;
        uint8_t *dst=focus_plate+y*4096;
        for (int x=0;x<1024;x++) {
            unsigned left=(X[x]>>8)*4;
            for (int c=0;c<4;c++)
                dst[4*x+c]=rsz_sample(a,b,left+c,left+c+4,X[x]&255,Y&255);
        }
    }
}

// Separable finite-aperture approximation. The source buffer is never
// re-used as feedback: changing zoom or focus always starts at the input.
static void optical_soften(int radius)
{
    static uint8_t tmp[sizeof(scene)];
    static uint16_t sums[4096], prefix[4*(1024+2*16+1)];
    assert(radius>=0 && radius<=16);  // lm.blur limit in lens.inc
    unsigned span=2*radius+1;
    // Exact integer division for both passes. Rounding the reciprocal up
    // adds less than (255*33+16)/2^19 < 1/33, below a quotient step.
    unsigned inv=((1u<<19)+span-1)/span;
    for (int y=0;y<682;y++) {
        const uint8_t *src=scene+y*4096;
        uint16_t acc[4]={0};
        // Replicate the endpoints. Prefixes wrap modulo 65536, but the
        // difference across at most 33 pixels always fits in 16 bits.
        for (int x=0;x<1024+2*radius;x++) {
            int pixel=MIN(1023,MAX(0,x-radius))*4;
            for (int c=0;c<4;c++)
                prefix[x*4+4+c]=(acc[c]+=src[pixel+c]);
        }
        uint8_t *dst=tmp+y*4096;
        for (int i=0;i<4096;i++) {
            uint16_t n=prefix[i+span*4]-prefix[i];
            dst[i]=((n+radius)*inv)>>19;
        }
    }
    // Slide all columns together in row order. Leave scene alpha intact.
    memset(sums,0,sizeof(sums));
    for (int k=-radius;k<=radius;k++)
        for (int i=0;i<4096;i++) sums[i]+=tmp[MAX(0,k)*4096+i];
    for (int y=0;y<682;y++) {
        uint8_t *dst=scene+y*4096;
        const uint8_t *enter=tmp+MIN(681,y+radius+1)*4096;
        const uint8_t *leave=tmp+MAX(0,y-radius)*4096;
        for (int x=0;x<4096;x+=4) {
            for (int i=x;i<x+3;i++) {
                unsigned n=sums[i];
                sums[i]=n+enter[i]-leave[i];
                dst[i]=((n+radius)*inv)>>19;
            }
        }
    }
}

static void scene_poll(void)
{
    static uint8_t last[11]={255,255,255,255};
    static int64_t next;
    if (ack_fd<0 || !linux_ddr || !panel_ddr) return;
    const uint8_t *ram=memory_region_get_ram_ptr(linux_ddr);
    const uint8_t *attr=(uint8_t *)memory_region_get_ram_ptr(panel_ddr)+0xd00c00;
    // Measured 1.01 input handlers for live view, COLOR, QS, MODE and touch focus.
    // Playback, menus, scanner and unknown pages get no picture underneath.
    uint64_t ui=ldq_le_p(ram+0x174f5168);
    // A ring turn enters MF review (+57f280) and returns to the
    // focus-area live handler (+574cb0). Both retain the sensor plane.
    bool live=ui==0x4d355e400ULL || ui==0x4d3574cb0ULL;
    bool preview=live || ui==0x4d357f280ULL || ui==0x4d3484dc0ULL || ui==0x4d347da10ULL ||
                 ui==0x4d35515d0ULL || ui==0x4d349f940ULL;
    // During PLAY -> live the SG stops briefly twice while the panel
    // keeps scanning. Retain its last input until the next sensor frame.
    // Capture still requires an active SG.
    bool visible=preview && (sensor_sync[0].active || scene_visible);
    bool cine=mode_switch==1;
    uint32_t mode=ldl_le_p(attr+0x2c4c);
    bool play=ui==0x4d34751e0ULL;
    // +0x3160 can change independently when browsing the other volume.
    uint32_t storage=ldl_le_p(attr+0x3308);
    unsigned step=preview && sensor_sync[0].active ? scene_geometry(attr,cine) : scene_step;
    uint8_t state[sizeof(last)]={mode<=12 ? mode : 0, live && sensor_sync[0].active, storage<=2 ? storage : 1, play};
    if (live && !cine) stw_le_p(state+4,step);
    // Stock SYSTEM > File Name/Number: independent STILL and CINE
    // settings. Publish with the active drive, never write guest counters.
    state[6]=ldl_le_p(attr+0x3404)==1;
    state[7]=ldl_le_p(attr+0x3560)==1;
    // Stock CINE editor commits the camera letter and reel number
    // separately. Never publish the tentative, highlighted list row.
    state[8]=attr[0x355c];
    stw_le_p(state+9,lduw_le_p(attr+0x355e));
    // The UI switches before DISP replaces the last decoded NV12 pair.
    // Continue to scan that pair until the sensor starts or the slot changes.
    unsigned slot=(disp[0x4260/4]>>8)&3;
    uint32_t *addr=&disp[0x4210/4+2*slot];
    bool retain=live && !visible && playback_loaded && addr[1]==4 && addr[9]==4 &&
                addr[0]==last_y && addr[8]==last_c;
    if (playing!=(play || retain) && playback_loaded) scene_changed=true;
    playing=play || retain;
    if (settings_ready && memcmp(last,state,sizeof(last)) && settings_valid(attr) &&
        g_file_set_contents("scene.state",(const char *)state,sizeof(state),NULL))
        memcpy(last,state,sizeof(last));
    if (scene_loaded && visible!=scene_visible)
        scene_changed=true;
    scene_visible=visible;
    if (play) scan_playback();
    else if (!retain) playback_loaded=false;
    int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    if (now<next) return;
    next=now+40000000;
    // Rename first so a newer publication can never be lost on unlink.
    static unsigned projected,blur;
    unsigned focal=lm.focal10 ? lm.focal10 : 180;
    bool changed=!rename("scene.next","scene.read");
    if (changed) {
        scene_loaded=load_bgra("scene.read",optical_input);
        unlink("scene.read");
    }
    if (changed || projected!=focal || blur!=lm.blur) {
        blur=lm.blur;
        if (scene_loaded) {
            if (changed || projected!=focal) {
                optical_project(focal);
                memset(texture_ready,0,sizeof(texture_ready));
            }
            projected=focal;
            memcpy(scene,focus_plate,sizeof(scene));
            if (blur) optical_soften(blur);
            if (step) scale_scene();
        }
        scene_changed=true;
    }
}

// Output 1 has two hardware outline generators in addition to OSD6/7.
// 1002 +0x947d0 uploads 64 AF origins with a common size, stroke and
// colour. +0x94450 uploads 32 individually styled face frames. The
// firmware also uses the latter for the inner stroke of AF indications.
typedef struct {
    uint32_t origin, size, stroke, colour;
} PanelOutline;
static PanelOutline panel_outlines[64+32];
static unsigned outline_count;
static uint32_t outline_origin;

static void sample_outlines(void)
{
    PanelOutline active[ARRAY_SIZE(panel_outlines)];
    unsigned count=0;
    uint64_t af=disp[0x5b20/4] | ((uint64_t)disp[0x5b24/4]<<32);
    for (unsigned i=0;i<64;i++) {
        if (!(af&(UINT64_C(1)<<i))) continue;
        active[count++]=(PanelOutline){disp[0x5a00/4+i],disp[0x5b00/4],
                                       disp[0x5b04/4],disp[0x5b08/4]};
    }
    uint32_t faces=disp[0x5b10/4];
    unsigned top=disp[0x5b14/4]&31; // FFDISPEN.MSFF
    for (unsigned slot=0;slot<=32;slot++) {
        if (slot==top) continue;
        unsigned i=slot==32?top:slot;
        if (!(faces&(1u<<i))) continue;
        active[count++]=(PanelOutline){disp[0x5800/4+i],disp[0x5880/4+i],
                                       disp[0x5900/4+i],disp[0x5980/4+i]};
    }
    // +0x28c4d0 and +0x28c910 add the panel's 28-pixel horizontal
    // offset. Undo the programmed OSD origin when cropping to 1024x682.
    uint32_t origin=disp[0x6208/4];
    size_t bytes=count*sizeof(*active);
    // The guest alternates banks even when their contents are identical.
    // A change of geometry or enable alone must refresh the LCD, without
    // pretending that a new OSD was submitted to the key scanner.
    if (count==outline_count && (!count || (origin==outline_origin &&
        memcmp(active,panel_outlines,bytes)==0))) return;
    memcpy(panel_outlines,active,bytes);
    if (unlikely(af_trace!=NULL)) {
        af_trace_green=0;
        for (unsigned i=0;i<count;i++)
            if (active[i].colour==0x66dd66 && active[i].size && active[i].stroke)
                af_trace_green++;
        af_log("scan %u %u",af_trace_green,count);
    }
    outline_count=count;
    outline_origin=origin;
    scene_changed=true;
}

static void scan_outlines(uint8_t *pixels)
{
    for (unsigned i=0;i<outline_count;i++) {
        const PanelOutline *p=&panel_outlines[i];
        int x=(int)(p->origin&0xffff)-(int)(outline_origin&0xffff);
        int y=(int)((p->origin>>16)&0x3fff)-(int)((outline_origin>>16)&0x3fff);
        int w=p->size&0xffff,h=(p->size>>16)&0x3fff;
        int dx=p->stroke&63,dy=(p->stroke>>16)&63;
        if (!w || !h || (!dx && !dy)) continue;
        int left=MAX(x,0),right=MIN(x+w,1024);
        // The frame generator stores R in the low byte. On AF-S failure
        // 1002 writes 0x006666ff and blinks the enable mask (FP2_SC p.93).
        // Our LCD is BGRA, unlike these packed RGB register fields.
        uint32_t pixel=0xff000000u | ((p->colour&0xff)<<16) |
                       (p->colour&0xff00) | ((p->colour>>16)&0xff);
        for (int row=MAX(y,0);row<MIN(y+h,682);row++) {
            uint8_t *line=pixels+row*4096;
            bool full=row<y+dy || row>=y+h-dy;
            int edge=full?right:MIN(x+dx,right);
            for (int col=left;col<edge;col++) stl_le_p(line+col*4,pixel);
            if (!full) {
                for (int col=MAX(x+w-dx,left);col<right;col++) stl_le_p(line+col*4,pixel);
            }
        }
    }
}

static void panel_present(void)
{
    static uint8_t pixels[1024*682*4];
    bool picture=scene_loaded && scene_visible;
    const uint8_t *input=scene_step?scaled_scene:scene;
    bool review=playing && playback_loaded;
    for(unsigned i=0;i<1024*682;i++) {
        // Most of the live LCD has two transparent OSD planes. Copy
        // four pixels at once, preserving the opaque panel alpha. The
        // active vertical limits are whole rows (multiples of 1024).
        if (!(i&3) && picture && i>=scene_top*1024 && i<scene_end*1024 &&
            !((ldq_le_p(previous[0]+i*2)|ldq_le_p(previous[1]+i*2))&0x000f000f000f000fULL)) {
            const uint64_t opaque=0xff000000ff000000ULL;
            stq_le_p(pixels+i*4,ldq_le_p(input+i*4)|opaque);
            stq_le_p(pixels+i*4+8,ldq_le_p(input+i*4+8)|opaque);
            i+=3;
            continue;
        }
        uint16_t fg=lduw_le_p(previous[0]+i*2),bg=lduw_le_p(previous[1]+i*2);
        unsigned a=fg&15,b=bg&15;
        bool show=picture && i>=scene_top*1024 && i<scene_end*1024;
        for(unsigned c=0;c<3;c++) {
            unsigned f=(fg>>(4+4*c))&15, g=(bg>>(4+4*c))&15;
            unsigned base=show ? input[4*i+c] : review ? playback[4*i+c] : 0;
            pixels[4*i+c]=((f*a*15+g*b*(15-a))*17+base*(15-b)*(15-a)+112)/225;
        }
        pixels[4*i+3]=255;
    }
    scan_outlines(pixels);
    // Studio begins polling after the first real scanout. The legacy
    // diagnostic input schedule is independent of the visual front end.
    if (ack_fd>=0 && !studio_ready) {
        studio_ready=true;
        timer_mod(key_timer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+40000000);
    }
    if (panel_dirty) pending_menu=0;
    if (panel_dirty && viewfinder_wait) {
        unlink("viewfinder.wait");
        viewfinder_wait=false;
    }
    if (panel_dirty && ack_fd>=0 && scanout_at) {
        key_scanout(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    }
    FILE *file=fopen("panel.tmp","wb");
    if (!file) return;
    bool ok=fwrite(pixels,1,sizeof(pixels),file)==sizeof(pixels);
    if (!fclose(file) && ok && !rename("panel.tmp","panel.bgra")) {
        panel_dirty=scene_changed=false;
        if (unlikely(af_trace!=NULL)) {
            af_log("lcd %u",af_trace_green);
            fflush(af_trace);
        }
    }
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
    if (live_panel) {
        scene_poll();
        sample_outlines();
        if (panel_dirty || (studio_ready && scene_changed)) panel_present();
    }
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
    if (unlikely(af_trace!=NULL)) af_trace_disp(a,disp);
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
