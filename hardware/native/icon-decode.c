// FP2 1.01 IM_RAW icon expansion, before constructing the disposable medium.
// Read one verified 3004.bin on stdin. Write the intermediate pixels on stdout.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static unsigned bit(const uint8_t *src, size_t i)
{
    return (src[i >> 3] >> (7 - (i & 7))) & 1;
}

static int expand(size_t length, size_t pixels)
{
    static const unsigned widths[]={0,4,3,2,1,5,6,7,8};
    uint8_t *src=malloc(length), *out=malloc(pixels);
    if (!src || !out || fread(src,1,length,stdin)!=length) return 1;
    size_t pos=0, bits=length*8;
    uint8_t value=0;
    for (size_t i=0;i<pixels;i++) {
        unsigned zeros=0;
        while (pos<bits && !bit(src,pos)) { zeros++; pos++; }
        if (pos==bits || zeros>=9) return 2;
        pos++;
        unsigned n=widths[zeros];
        if (pos+n>bits) return 3;
        int delta=0;
        for (unsigned j=0;j<n;j++) delta=(delta<<1)|bit(src,pos++);
        if (n && delta<(1<<(n-1))) delta-=(1<<n)-1;
        value=(uint8_t)(value+delta);
        out[i]=value;
    }
    if (bits-pos>=256) return 4;
    while (pos<bits) if (!bit(src,pos++)) return 5;
    if (fwrite(out,1,pixels,stdout)!=pixels) return 6;
    free(src);
    free(out);
    return 0;
}

int main(void)
{
    uint32_t header[128];
    if (fread(header,1,512,stdin)!=512 || header[0]!=0x2880000 ||
        header[1]!=3 || header[2]!=0xf00000) return 7;
    size_t left=header[0];
    for (unsigned i=0;i<3;i++) {
        size_t size=header[i+3], pixels=left<header[2]?left:header[2];
        if (!size || size>pixels || size%32) return 8;
        int err=expand(size,pixels);
        if (err) return err;
        left-=pixels;
    }
    return left || fgetc(stdin)!=EOF || fflush(stdout);
}
