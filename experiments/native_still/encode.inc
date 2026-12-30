// SPDX-License-Identifier: GPL-2.0-or-later
// Virtual JPEG DMA for the 1.01 IM_JPEG encoding direction.
#include <turbojpeg.h>
static MemoryRegion *idma_window(uint64_t addr, uint64_t *base);
static uint8_t *jpeg_span(uint64_t pa,uint64_t n, bool output) {
    uint64_t start;
    MemoryRegion *mr=idma_window(pa,&start);
    if(!n || pa<start || n>memory_region_size(mr) || pa-start>memory_region_size(mr)-n)return NULL;
    if(output)memory_region_set_dirty(mr,pa-start,n);
    return (uint8_t*)memory_region_get_ram_ptr(mr)+(pa-start);
}
static unsigned jpeg_encode(uint8_t *b){
    unsigned w=ldl_le_p(b+0x418)&65535,h=ldl_le_p(b+0x41c)&65535;
    unsigned py=ldl_le_p(b+0x410)&0xfffff,pc=ldl_le_p(b+0x414)&0xfffff;
    uint64_t sy=(uint64_t)ldl_le_p(b+0x430)<<4,sc=(uint64_t)ldl_le_p(b+0x434)<<4;
    uint64_t dst=(uint64_t)ldl_le_p(b+0x440)<<4;
    uint64_t limit=(uint64_t)ldl_le_p(b+0x458)*512;
    fprintf(stderr,"J9 submit %ux%u p=%u/%u Y=%llx C=%llx D=%llx cap=%llu\n",w,h,py,pc,(long long)sy,(long long)sc,(long long)dst,(long long)limit);
    if(!w||!h||w>8192||h>8192||(w&1)||py<w||pc<w||!limit)return 0;
    const uint8_t *y=jpeg_span(sy,(uint64_t)(h-1)*py+w,false);
    const uint8_t *c=jpeg_span(sc,(uint64_t)(h-1)*pc+w,false);
    if(!y||!c)return 0;
    uint8_t *uv=g_try_malloc((size_t)w*h);
    if(!uv)return 0;
    unsigned size=w*h/2;
    for(unsigned j=0;j<h;j++)for(unsigned i=0;i<w/2;i++){
        uv[j*(w/2)+i]=c[(size_t)j*pc+2*i];
        uv[size+j*(w/2)+i]=c[(size_t)j*pc+2*i+1];
    }
    const unsigned char *planes[]={y,uv,uv+size};
    int pitches[]={py,w/2,w/2};
    unsigned char *raw=NULL;
    unsigned long n=0;
    tjhandle codec=tjInitCompress();
    int rc=codec?tjCompressFromYUVPlanes(codec,planes,w,pitches,h,TJSAMP_422,&raw,&n,90,0):-1;
    uint8_t *out=(!rc && n && n<=limit)?jpeg_span(dst,n,true):NULL;
    if(out)memcpy(out,raw,n);
    if(raw)tjFree(raw);
    if(codec)tjDestroy(codec);
    g_free(uv);
    fprintf(stderr,"J9 result %lu Y=%u C=%u,%u\n",out?n:0,y[0],c[0],c[1]);
    return out?n:0;
}
