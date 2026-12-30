// SPDX-License-Identifier: GPL-2.0-or-later
// 1002 still RSZ, NV16 output. The input signal is a display-referred
// Studio raster. Model the packed R2Y source at the scaler, before OSD.
// No guest metadata, pathname or shutter events are consulted here.
static void still_raster(uint8_t *src,uint8_t *out,uint8_t *core)
{
    if (ldl_le_p(out+16)!=0x11 || ldl_le_p(src+16)!=1)return;
    unsigned w=ldl_le_p(core+0x2c), h=ldl_le_p(core+0x30);
    unsigned pitch=ldl_le_p(out+0x38),in=ldl_le_p(src+0x38);
    unsigned cols=ldl_le_p(core+0x18),rows=ldl_le_p(core+0x1c);
    unsigned scale=ldl_le_p(core+0x20), dx=ldl_le_p(core+16),dy=ldl_le_p(core+20);
    unsigned x0=ldl_le_p(core+8),y0=ldl_le_p(core+12);
    uint64_t ay=ldq_le_p(out+32),ac=ldq_le_p(out+40);
    uint64_t sy=ldq_le_p(src+32),sc=ldq_le_p(src+40);
    if(!w||!h||w>pitch||pitch!=ldl_le_p(out+60)||w>8192||h>8192||
       cols<2||!rows||cols>8192||rows>8192||in!=ldl_le_p(src+60)||
       ((w|cols|pitch|in)&1)||scale>3||!dx||!dy||dx>65535||dy>65535||
       ay<0x5e0000000ULL || ac<0x5e0000000ULL)return;
    uint64_t span=(uint64_t)pitch*(h-1)+w;
    if(ay+span>ac)return;
    uint8_t *y=jpeg_span(ay,span,true),*c=jpeg_span(ac,span,true);
    if(!y||!c)return;
    dx<<=scale;dy<<=scale;
    bool raw=(ldl_le_p(src+12)&0x200)!=0;
    fprintf(stderr,"STILL RSZ %ux%u -> %ux%u x%u, Y=%llx C=%llx raw=%d\n",cols,rows,w,h,pitch,(long long)ay,(long long)ac,raw);
    if(raw) {
        // Full-frame 3:2. Two 10-bit packed input tiles separated by
        // 4016 bytes (3012 samples). Account for the left guard pixels.
        if(in!=8192 || (sy&8191)!=(sc&8191) || (sy&8191)%4)return;
        int start=(sy&8191)*3/4;
        // In the observed two-tile layout the output origin is
        // 6 pixels before the main buffer on the left and 4 into the
        // overlap on the right. The half-size output has no guard.
        if (!scale && (sy&8191)==0) start=-6;
        else if (start) start-=4;
        unsigned width=6016;
        unsigned height=rows>6?rows-6:rows;
        for(unsigned j=0;j<h;j++) {
            unsigned v=MIN(681u,(unsigned)((((uint64_t)y0+j*dy)*682/height)>>14));
            const uint8_t *row=scene+v*4096;
            for(unsigned i=0;i<w;i+=2) {
                int usum=0,vsum=0;
                for(unsigned k=0;k<2;k++){
                    int ix=start+(int)((x0+(i+k)*dx)>>14);
                    unsigned u=CLAMP(ix*1024/(int)width,0,1023);
                    const uint8_t *p=row+4*u;
                    int r=scene_loaded?p[2]:0,g=scene_loaded?p[1]:0,b=scene_loaded?p[0]:0;
                    y[i+k]=(77*r+150*g+29*b+128)>>8;
                    usum+=-43*r-85*g+128*b;
                    vsum+=128*r-107*g-21*b;
                }
                c[i]=CLAMP(128+((usum+256)>>9),0,255);
                c[i+1]=CLAMP(128+((vsum+256)>>9),0,255);
            }
            y+=pitch;c+=pitch;
        }
    } else {
        if(cols>in || sy<0x5e0000000ULL || sc<0x5e0000000ULL)return;
        uint64_t len=(uint64_t)in*(rows-1)+cols;
        const uint8_t *l=jpeg_span(sy,len,false),*uv=jpeg_span(sc,len,false);
        if(!l||!uv)return;
        for(unsigned j=0;j<h;j++){
            size_t v=(size_t)MIN(((y0>>14)+((j*dy)>>14)),rows-1)*in;
            for(unsigned i=0;i<w;i++){
                unsigned u=MIN((x0+i*dx)>>14,cols-1);
                y[i]=l[v+u];c[i]=uv[v+(u&~1u)+(i&1)];
            }
            y+=pitch;c+=pitch;
        }
    }
}
