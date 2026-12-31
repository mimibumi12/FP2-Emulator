// FP2 1002: +394940 issues 20-byte PBLM cells; +1922b0 consumes
// a Q6 minimum, its neighbours, competing SAD and brightness extrema.
// The Studio input represents a single plane at 500 mm.
// Horizontal matching costs depend on the projected texture, not the
// motor position. Reuse these across exposures of a static input. The
// per-frame displacement and contrast response are always measured anew.
typedef struct {
    uint16_t left, right, far_left, far_right;
    uint8_t lo,hi;
} AFTexture;
// display.inc clears all these flags after each new optical projection.
enum { AF_GRIDS=5, AF_WINDOWS=AF_GRIDS, AF_TILES=AF_WINDOWS+1, AF_LUMA=AF_TILES+2 };
static AFTexture texture[AF_GRIDS][45*27];
static bool texture_ready[AF_LUMA+1];

// All grids sample the same unblurred projection. Duplicate the final
// column and row for the +1 window gradients and +2 horizontal tile taps,
// exactly as clamping each source coordinate at the edge would do.
static uint8_t phase_luma[683][1026];
static void prepare_phase_luma(void)
{
    if (texture_ready[AF_LUMA]) return;
    for (int y=0;y<682;y++) {
        uint8_t *row=phase_luma[y];
        for (int x=0;x<1024;x++) {
            const uint8_t *p=focus_plate+y*4096+x*4;
            row[x]=(29*p[0]+150*p[1]+77*p[2])>>8;
        }
        row[1024]=row[1025]=row[1023];
    }
    memcpy(phase_luma[682],phase_luma[681],sizeof(phase_luma[681]));
    texture_ready[AF_LUMA]=true;
}

// Hold the exposure midpoint across all phase DMA grids for this VD.
// A serial position reply can arrive between two grid measurements.
static int exposure_error;
static void phase_measure(const uint8_t *r)
{
    if (!lm.mounted || !panel_ddr) return;
    unsigned shape=ldl_le_p(r+0x4c),step=ldl_le_p(r+0x7c);
    int nx,ny;
    // Measured grids at +196cxx. Do not write an unknown DMA geometry.
    if (shape==0x14905c0 && step==0xc0020) {nx=45;ny=27;}
    else if (shape==0x14901f0 && step==0xc0010) {nx=29;ny=27;}
    else if (shape==0x390112 && step==0x8001e) {nx=8;ny=7;}
    else if (shape==0x390075 && step==0x80017) {nx=4;ny=7;}
    else if ((shape==0x90030 || shape==0x90040) && step==0x10001) {nx=1;ny=1;}
    else if (shape==0x80030 && step==0x80010) {nx=1;ny=1;}
    else return;
    uint64_t addr=ldq_le_p(r+0x60);
    if (addr<0x425309300ULL || addr+20*nx*ny>0x42533a700ULL || (addr&255)) return;
    size_t off=addr-0x400000000ULL;
    if (off+20*nx*ny>memory_region_size(panel_ddr)) return;
    uint8_t *out=(uint8_t *)memory_region_get_ram_ptr(panel_ddr)+off;
    memset(out,0,20*nx*ny);
    // +191b40/+191de8 use full pitch. +192080/+192350 use
    // triple pitch. +19259c uses the centre descriptor's pitch (9).
    // All three subtract half a full-pitch sample. Convert the same
    // encoder displacement to each correlation grid's Q6 coordinates.
    int pitch=shape==0x80030 ? 9 :
              (nx==29 || nx==4 || shape==0x90030) ? 3 : 1;
    // Estimate Q6 parallax per encoder count from both directions of
    // the 18 mm scan. A symmetric gain overcorrected the return pass.
    // Interpolate to tele. Zero displacement stays at the optical plane,
    // independent of the direction of travel or the AF result.
    double zoom=(CLAMP((int)lm.focal10,180,400)-180)/220.;
    int error=exposure_error;
    double wide=error>0 ? .069 : .099;
    double tele=error>0 ? .069 : .073;
    double displacement=error*(wide+(tele-wide)*zoom);
    int phase=CLAMP(16*64+lrint((displacement-32.)/pitch),1,32*64-1);
    int grid=nx==45?0:nx==29?1:nx==8?2:nx==4?3:4;
    AFTexture *cells=texture[grid];
    if (scene_loaded && !texture_ready[grid]) {
        prepare_phase_luma();
        for (int y=0;y<ny;y++) for (int x=0;x<nx;x++) {
            int cx=512+(2*x+1-nx)*(nx>10?512/nx:12);
            int cy=341+(2*y+1-ny)*(ny>10?341/ny:12);
            unsigned lo=255,hi=0,sad[5]={0};
            // Accepted grids keep 28 <= cx <= 996 and 29 <= cy <= 653.
            for (int j=-9;j<=9;j+=3) {
                const uint8_t *row=phase_luma[cy+j]+cx-17;
                for (int i=0;i<31;i++) {
                    unsigned first=row[i+2];
                    lo=MIN(lo,first);hi=MAX(hi,first);
                    for (int k=0;k<5;k++) sad[k]+=4*abs((int)first-row[i+k]);
                }
            }
            cells[nx*y+x]=(AFTexture){MIN(sad[1],65534u),MIN(sad[3],65534u),
                MIN(sad[0],65534u),MIN(sad[4],65534u),lo,hi};
        }
        texture_ready[grid]=true;
    }
    if (scene_loaded) for (int i=0;i<nx*ny;i++) {
        const AFTexture *t=cells+i;
        if (t->hi<=t->lo) continue;
        uint8_t *cell=out+20*i;
        stw_le_p(cell+2,MIN(t->far_left,t->far_right));
        stl_le_p(cell+4,phase<<8);
        stw_le_p(cell+8,t->left);
        stw_le_p(cell+10,t->right);
        stw_le_p(cell+12,t->far_left);
        stw_le_p(cell+14,t->far_right);
        cell[16]=t->lo;cell[17]=t->hi;
    }
    memory_region_set_dirty(panel_ddr,off,nx*ny*20);
}

// +ae0e0 configures eighteen windows per channel. Their result fields
// are read by +ae2a0, +ae2f0 and +ae310. Estimate the edge response of
// the virtual scene through the lens, including zero response on black.
// Contrast half-width is in motor counts, not preview pixels. The
// running V020 curve spans more encoder steps per dioptre at tele.
// Widths are estimates from sweeps, not per-unit calibration.
// Contrast is integrated over the preceding exposure and read out
// one frame later. Estimate its midpoint from two measured encoder
// positions. Never mix different zoom projections or stale sessions.
static double contrast_error;
static void contrast_expose(bool fast)
{
    static unsigned focal;
    static int previous,older;
    int current=lm.position-lm.reference;
    if (!fast || !lm.mounted || focal!=lm.focal10) previous=older=current;
    exposure_error=current;
    contrast_error=(previous+older)*.5;
    older=previous;
    previous=current;
    focal=lm.mounted ? lm.focal10 : 0;
}

static double focus_response(void)
{
    double zoom=(CLAMP((int)lm.focal10,180,400)-180)/220.;
    double error=contrast_error/(256.+192.*zoom);
    return 1./(1.+error*error);
}

typedef struct {
    int x0,x1,y0,y1;
    unsigned luma,edges,peak;
} AFWindowTexture;

static void contrast_measure(uint8_t *af)
{
    if (!lm.mounted || !scene_loaded) return;
    double attenuation=focus_response();
    unsigned full_w=ldl_le_p(af+0x1c)&16383,full_h=ldl_le_p(af+0x18)&16383;
    if (!full_w || !full_h) return;
    // The two channels can move or resize their windows independently.
    // Cache only the unattenuated integrals over the actual sampled bounds.
    static AFWindowTexture cache[2][18];
    if (!texture_ready[AF_WINDOWS]) {
        prepare_phase_luma();
        memset(cache,0,sizeof(cache));
        texture_ready[AF_WINDOWS]=true;
    }
    AFWindowTexture *windows=cache[af==sensor_regs->bytes+0x24000];
    for (int i=0;i<18;i++) {
        uint8_t *w=af+0x400+128*i;
        int x=ldl_le_p(w+16)&16383,y=ldl_le_p(w+12)&16383;
        int width=ldl_le_p(w+24)&4095,height=ldl_le_p(w+20)&4095;
        if (!width || !height) continue;
        int x0=MIN(x*1024/full_w,1024),x1=MIN((x+width)*1024/full_w,1024);
        int y0=MIN(y*682/full_h,682),y1=MIN((y+height)*682/full_h,682);
        AFWindowTexture *t=windows+i;
        if (t->x0!=x0 || t->x1!=x1 || t->y0!=y0 || t->y1!=y1) {
            unsigned luma=0,dx=0,dy=0,peak=0;
            for (int j=y0;j<y1;j++) for (int k=x0;k<x1;k++) {
                int a=phase_luma[j][k];
                int hx=abs(a-phase_luma[j][k+1]);
                int hy=abs(a-phase_luma[j+1][k]);
                luma+=a;
                dx+=hx;
                dy+=hy;
                peak=MAX(peak,(unsigned)MAX(hx,hy));
            }
            *t=(AFWindowTexture){x0,x1,y0,y1,luma,dx+dy,peak};
        }
        // Estimate three bands from the two-axis edge integral. The
        // projected plate loses high-frequency energy when enlarged.
        // Interpolate empirical 12-bit gains from the two end stops;
        // retain zero response on a flat patch at every zoom setting.
        static const double wide[3]={32.,15.36,8.},tele[3]={48.,40.,28.};
        static const double width_scale[3]={1.,.7,.5};
        double zoom=(CLAMP((int)lm.focal10,180,400)-180)/220.;
        for (int j=0;j<3;j++) {
            double scale=width_scale[j];
            double mtf=1./(1.+(1./attenuation-1.)/(scale*scale));
            double gain=wide[j]+(tele[j]-wide[j])*zoom;
            unsigned response=MIN(0x3fffffU,(unsigned)(t->edges*mtf*gain));
            stl_le_p(w+0x1c+4*j,response);
            stl_le_p(w+0x28+4*j,response);
            stl_le_p(w+0x44+4*j,response);
        }
        double total=t->luma*16.*full_h/682*full_w/1024;
        stl_le_p(w+0x34,(uint32_t)MIN(total,UINT32_MAX));
        stl_le_p(w+0x3c,t->peak*16*attenuation);
        stl_le_p(w+0x40,t->peak*16*attenuation);
    }
}

// 1002 +3a1800 reads the two tile arrays via +b5e30 and +ae360.
// The measured grids are 12x15 and 11x15, in column-major order.
// Use the same optical image as the window statistics.
static void contrast_tiles(int channel)
{
    if (!lm.mounted || !scene_loaded || (unsigned)channel>=2) return;
    static uint32_t energy[2][12*15];
    uint32_t tile[12*15];
    unsigned width=12-channel;
    if (!texture_ready[AF_TILES+channel]) {
        prepare_phase_luma();
        for (unsigned x=0;x<width;x++) for (unsigned y=0;y<15;y++) {
            unsigned sum=0;
            for (unsigned row=y*682/15;row<(y+1)*682/15;row+=2) {
                for (unsigned col=x*1024/width;col<(x+1)*1024/width;col+=2) {
                    int left=phase_luma[row][col];
                    int right=phase_luma[row][col+2];
                    sum+=abs(left-right);
                }
            }
            energy[channel][x*15+y]=sum;
        }
        texture_ready[AF_TILES+channel]=true;
    }
    double attenuation=focus_response();
    for (unsigned i=0;i<width*15;i++)
        tile[i]=cpu_to_le32((unsigned)(energy[channel][i]*4*attenuation));
    cpu_physical_memory_write(0x16824000+channel*1024,tile,width*15*4);
}

// +392460..+392584 consumes 24 x 16 cells. Each row contains a
// plane of 24 sums, 24 four-word records, then 128 unused bytes per
// cell. The four channels are divided by window area in the camera.
// Use a monochrome meter for the sRGB plate (no calibrated CFA/WB).
static void meter_measure(const uint8_t *w,const uint8_t *writer)
{
    if (!scene_loaded || !panel_ddr || (ldl_le_p(w)&3)!=1 ||
        ldl_le_p(w+4)!=6 || ldl_le_p(w+0x28)!=16 || ldl_le_p(w+0x2c)!=24 ||
        ldl_le_p(writer+0x18)!=0x400) return;
    uint64_t addr=ldq_le_p(writer+0x40);
    // Eight live-view buffers, rotated by the camera (+3930e0).
    if (addr<0x4251f8200ULL || addr>0x4252d2a80ULL ||
        (addr-0x4251f8200ULL)%0x1f380) return;
    size_t off=addr-0x400000000ULL;
    if (off+384*148>memory_region_size(panel_ddr)) return;
    uint8_t *p=(uint8_t*)memory_region_get_ram_ptr(panel_ddr)+off;
    unsigned area=(ldl_le_p(w+0x10)&511)*(ldl_le_p(w+0x1c)&1023);
    // Virtual sensitivity estimate. SG0 frame lines minus SPI shutter
    // start gives integration. 0x40 is inverse analogue gain, 0x5a
    // the digital gain stage. The Studio plate has no photometric units.
    const uint8_t *s=sensor_spi.reg;
    const uint8_t *sg=sensor_regs->bytes+0x800;
    double lines=ldl_le_p(sg+0x18)+ldl_le_p(sg+0x1c);
    double integ=MAX(1.,lines-lduw_le_p(s+5));
    double gain=4096./(4096.-MIN(3840,lduw_le_p(s+0x40)))*(1u<<(s[0x5a]&3));
    double scale=128.*integ*gain/2360.;
    static double linear[256];
    if (!linear[255]) for (int i=0;i<256;i++) {
        double v=i/255.;
        linear[i]=v<=0.04045 ? v/12.92 : pow((v+0.055)/1.055,2.4);
    }
    for (int y=0;y<16;y++,p+=24*148) for (int x=0;x<24;x++) {
        double sum=0;
        for (int j=0;j<8;j++) for (int i=0;i<8;i++) {
            int cx=((16*x+2*i+1)*1024)/(16*24);
            int cy=((16*y+2*j+1)*682)/(16*16);
            const uint8_t *q=scene+cy*4096+cx*4;
            double light=.2126*linear[q[2]]+.7152*linear[q[1]]+.0722*linear[q[0]];
            sum+=MIN(4095.,light*scale);
        }
        unsigned v=(unsigned)(sum*area/64.+.5);
        stl_le_p(p+x*4,v);
        for (int k=1;k<4;k++) stl_le_p(p+24*4+x*16+k*4,v);
    }
    memory_region_set_dirty(panel_ddr,off,384*148);
}
