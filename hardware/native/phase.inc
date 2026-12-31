// FP2 1002: +394940 issues 20-byte PBLM cells; +1922b0 consumes
// a Q6 minimum, its neighbours, competing SAD and brightness extrema.
// The Studio input represents a single plane at the nominal far focus.
// Synthesise a pair of sub-aperture samples from its horizontal gradient.
static unsigned phase_luma(int x,int y)
{
    const uint8_t *p=scene+CLAMP(y,0,681)*4096+CLAMP(x,0,1023)*4;
    return (29*p[0]+150*p[1]+77*p[2])>>8;
}

static void phase_measure(const uint8_t *r)
{
    if (!lm.bank || !panel_ddr) return;
    unsigned shape=ldl_le_p(r+0x4c),step=ldl_le_p(r+0x7c);
    int nx,ny;
    // Measured grids at +196cxx. Do not write an unknown DMA geometry.
    if (shape==0x14905c0 && step==0xc0020) {nx=45;ny=27;}
    else if (shape==0x14901f0 && step==0xc0010) {nx=29;ny=27;}
    else if (shape==0x390112 && step==0x8001e) {nx=8;ny=7;}
    else if (shape==0x390075 && step==0x80017) {nx=4;ny=7;}
    else if (shape==0x80030 && step==0x80010) {nx=1;ny=1;}
    else return;
    uint64_t addr=ldq_le_p(r+0x60);
    if (addr<0x425309300ULL || addr+20*nx*ny>0x42533a700ULL || (addr&255)) return;
    size_t off=addr-0x400000000ULL;
    if (off+20*nx*ny>memory_region_size(panel_ddr)) return;
    uint8_t *out=(uint8_t *)memory_region_get_ram_ptr(panel_ddr)+off;
    memset(out,0,20*nx*ny);
    // +19234c scales the fraction by three and subtracts half a pixel.
    // One cell of displacement per 32 encoder counts is a virtual gain.
    int phase=CLAMP(16*64-11+(lm.position-lm.reference)*2,0,31*64);
    if (scene_loaded) for (int y=0;y<ny;y++) for (int x=0;x<nx;x++) {
        int cx=512+(2*x+1-nx)*(nx>10?512/nx:12);
        int cy=341+(2*y+1-ny)*(ny>10?341/ny:12);
        unsigned lo=255,hi=0,sad[5]={0};
        for (int j=-9;j<=9;j+=3) for (int i=-15;i<16;i++) {
            unsigned first=phase_luma(cx+i,cy+j);
            lo=MIN(lo,first);hi=MAX(hi,first);
            for (int k=0;k<5;k++) {
                int second=phase_luma(cx+i+k-2,cy+j);
                sad[k]+=4*abs((int)first-second);
            }
        }
        uint8_t *cell=out+20*(nx*y+x);
        if (hi<=lo) continue;
        for (int k=0;k<5;k++) sad[k]=MIN(sad[k],65534u);
        stw_le_p(cell,sad[2]);
        stw_le_p(cell+2,MIN(sad[0],sad[4]));
        stl_le_p(cell+4,phase<<8);
        stw_le_p(cell+8,sad[1]);
        stw_le_p(cell+10,sad[3]);
        stw_le_p(cell+12,sad[0]);
        stw_le_p(cell+14,sad[4]);
        cell[16]=lo;cell[17]=hi;
    }
    memory_region_set_dirty(panel_ddr,off,nx*ny*20);
}

// +ae0e0 configures eighteen windows per channel. Their result fields
// are read by +ae2a0, +ae2f0 and +ae310. Estimate the edge response of
// the virtual scene through the lens, including zero response on black.
static void contrast_measure(uint8_t *af)
{
    if (!lm.bank || !scene_loaded) return;
    int error=lm.position-lm.reference;
    double attenuation=1.0/(1.0+(double)error*error/4096.);
    for (int i=0;i<18;i++) {
        uint8_t *w=af+0x400+128*i;
        int x=ldl_le_p(w+16)&16383,y=ldl_le_p(w+12)&16383;
        int width=ldl_le_p(w+24)&4095,height=ldl_le_p(w+20)&4095;
        if (!width || !height) continue;
        int x0=MIN(x/3,1024),x1=MIN((x+width)/3,1024);
        int y0=MIN(y/3,682),y1=MIN((y+height)/3,682);
        unsigned luma=0,dx=0,dy=0,peak=0;
        for (int j=y0;j<y1;j++) for (int k=x0;k<x1;k++) {
            int a=phase_luma(k,j);
            int hx=abs(a-(int)phase_luma(k+1,j));
            int hy=abs(a-(int)phase_luma(k,j+1));
            luma+=a;
            dx+=hx;
            dy+=hy;
            peak=MAX(peak,(unsigned)MAX(hx,hy));
        }
        unsigned h=MIN(0x3fffff,(int)(dx*attenuation*16));
        unsigned v=MIN(0x3fffff,(int)(dy*attenuation*16));
        for (int j=0;j<3;j++) {
            stl_le_p(w+0x1c+4*j,h);
            stl_le_p(w+0x28+4*j,v);
            stl_le_p(w+0x44+4*j,v);
        }
        stl_le_p(w+0x34,luma);
        stl_le_p(w+0x3c,peak*16*attenuation);
        stl_le_p(w+0x40,peak*16*attenuation);
    }
}

// 1002 +3a1800 reads the two tile arrays via +b5e30 and +ae360.
// The measured grids are 12x15 and 11x15, in column-major order.
// Use the same optical image as the window statistics.
static void contrast_tiles(int channel)
{
    if (!lm.bank || !scene_loaded) return;
    uint32_t tile[12*15];
    unsigned width=12-channel;
    for (unsigned x=0;x<width;x++) for (unsigned y=0;y<15;y++) {
        unsigned sum=0;
        for (unsigned row=y*682/15;row<(y+1)*682/15;row+=2) {
            for (unsigned col=x*1024/width;col<(x+1)*1024/width;col+=2) {
                int left=phase_luma(col,row);
                int right=phase_luma(col+2,row);
                sum+=abs(left-right);
            }
        }
        tile[x*15+y]=cpu_to_le32(sum*4);
    }
    cpu_physical_memory_write(0x16824000+channel*1024,tile,width*15*4);
}
