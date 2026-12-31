// Compare hot sensor statistics to fresh integrations with identical inputs.
// cc -O3 -Ihardware/native tests/phase_stats.c -lm -o <temporary executable>
// For a before/after comparison compile once per include directory and
// compare their --dump stdout byte-for-byte. Benchmark without --dump.
#include <assert.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
#define CLAMP(v,l,h) MIN(MAX(v,l),h)
#define memory_region_get_ram_ptr(p) (p)
#define memory_region_set_dirty(...) ((void)0)
#define memory_region_size(p) 0x2533a700u
#define cpu_to_le32(v) (v)
static uint16_t lduw_le_p(const void *p) { uint16_t v; memcpy(&v,p,2); return v; }
static uint32_t ldl_le_p(const void *p) { uint32_t v; memcpy(&v,p,4); return v; }
static uint64_t ldq_le_p(const void *p) { uint64_t v; memcpy(&v,p,8); return v; }
static void stw_le_p(void *p,uint16_t v) { memcpy(p,&v,2); }
static void stl_le_p(void *p,uint32_t v) { memcpy(p,&v,4); }

static uint8_t scene[1024*682*4],focus_plate[sizeof(scene)],*panel_ddr;
static bool scene_loaded=true;
static struct { int position,reference; unsigned focal10; bool mounted; } lm={7050,7100,180,true};
static struct { uint8_t reg[256]; } sensor_spi;
static struct { uint8_t bytes[0x26000]; } bank,*sensor_regs=&bank;
static uint8_t tiles[2][1024];
static void cpu_physical_memory_write(uint64_t dest,const void *p,size_t n)
{
    unsigned ch=(dest-0x16824000)/1024;
    assert(ch<2 && dest==0x16824000+ch*1024 && n==(12-ch)*15*4);
    memcpy(tiles[ch],p,n);
}
#include "phase.inc"

static const uint32_t grids[][2]={
    {0x14905c0,0xc0020},{0x14901f0,0xc0010},{0x390112,0x8001e},{0x390075,0x80017},
    {0x90030,0x10001},{0x90040,0x10001},{0x80030,0x80010}
};
static const uint64_t dma=0x425309300ULL;
static void phase(unsigned grid)
{
    uint8_t r[128]={0};
    stl_le_p(r+0x4c,grids[grid][0]);
    stl_le_p(r+0x7c,grids[grid][1]);
    memcpy(r+0x60,&dma,sizeof(dma));
    phase_measure(r);
}

static uint8_t *af(int ch) { return bank.bytes+0x22000+ch*0x2000; }
static void project(unsigned pattern)
{
    uint32_t seed=123;
    for (size_t i=0;i<sizeof(focus_plate);i++) {
        seed=seed*1664525+1013904223;
        focus_plate[i]=pattern==0 ? 0 : pattern==1 ? 255 : (uint8_t)(seed>>24);
    }
    // Same invalidation boundary as display.inc immediately after optical_project.
    memset(texture_ready,0,sizeof(texture_ready));
}

static void windows(void)
{
    for (int c=0;c<2;c++) {
        stl_le_p(af(c)+0x1c,6016);
        stl_le_p(af(c)+0x18,4012);
        for (int i=0;i<18;i++) {
            uint8_t *w=af(c)+0x400+128*i;
            stl_le_p(w+16,1003*(i%6)+c*11);
            stl_le_p(w+12,1338*(i/6)+c*23);
            stl_le_p(w+24,1003);
            stl_le_p(w+20,1338);
        }
    }
}

static void measure(void)
{
    for (int c=0;c<2;c++) {
        contrast_measure(af(c));
        contrast_tiles(c);
    }
}

static void check(bool dump)
{
    contrast_expose(false);
    enum { grids_count=sizeof(grids)/sizeof(grids[0]) };
    static uint8_t samples[grids_count][45*27*20];
    uint8_t hot[2][0x2000],cells[sizeof(tiles)];
    uint8_t *out=panel_ddr+(dma-0x400000000ULL);
    // First exercise the existing cache after moving the motor or windows.
    for (unsigned grid=0;grid<grids_count;grid++) {
        memset(out,0xa5,sizeof(samples[grid]));
        phase(grid);
        memcpy(samples[grid],out,sizeof(samples[grid]));
    }
    measure();
    for (int c=0;c<2;c++) memcpy(hot[c],af(c),sizeof(hot[c]));
    memcpy(cells,tiles,sizeof(cells));
    if (dump) {
        fwrite(samples,1,sizeof(samples),stdout);
        fwrite(hot,1,sizeof(hot),stdout);
        fwrite(cells,1,sizeof(cells),stdout);
    }
    // Then force reintegration, with contrast requesting the plate first.
    memset(texture_ready,0,sizeof(texture_ready));
    measure();
    for (int c=0;c<2;c++) assert(memcmp(hot[c],af(c),sizeof(hot[c]))==0);
    assert(memcmp(cells,tiles,sizeof(cells))==0);
    for (unsigned grid=0;grid<grids_count;grid++) {
        memset(out,0xa5,sizeof(samples[grid]));
        phase(grid);
        assert(memcmp(samples[grid],out,sizeof(samples[grid]))==0);
    }
}

int main(int argc,char **argv)
{
    // 120 Hz readout uses the midpoint of the previous two edges.
    lm.position=lm.reference-100;
    contrast_expose(false);
    assert(contrast_error==-100);
    lm.position+=40;
    contrast_expose(true);
    assert(contrast_error==-100 && exposure_error==-60);
    lm.position+=40;
    contrast_expose(true);
    assert(contrast_error==-80 && exposure_error==-20);
    lm.focal10=400;
    contrast_expose(true);
    assert(contrast_error==-20 && exposure_error==-20);
    lm.focal10=180;
    lm.position=lm.reference;
    contrast_expose(false);
    assert(focus_response()==1.);
    bool dump=argc==2&&!strcmp(argv[1],"--dump");
    panel_ddr=calloc(1,memory_region_size(panel_ddr));
    assert(panel_ddr);
    windows();
    for (int k=0;k<3;k++) {
        project(k);
        for (int j=0;j<6;j++) {
            lm.focal10=180+44*j;
            lm.position=lm.reference+900-300*j;
            check(dump);
            if (k==0) assert(ldl_le_p(af(0)+0x434)==0);
            if (k==1) assert(ldl_le_p(af(0)+0x434)>0);
        }
    }
    stl_le_p(af(0)+0x410,511);
    stl_le_p(af(1)+0x414,1);
    check(dump);
    // Same sampled bounds can still represent different sensor sizes.
    stl_le_p(af(0)+0x1c,6015);
    check(dump);
    stl_le_p(af(1)+0x410,6015);
    stl_le_p(af(1)+0x414,4011);
    check(dump);
    stl_le_p(af(0)+0x1c,2048);
    stl_le_p(af(1)+0x18,1366);
    check(dump);
    stl_le_p(af(1)+0x418,0);
    stl_le_p(af(0)+0x1c,0);
    check(dump);
    scene_loaded=false;
    check(dump);
    scene_loaded=true;
    lm.mounted=false;
    check(dump);
    lm.mounted=true;
    windows();
    project(2);
    phase(0);phase(1);
    measure();
    for (int mode=0;mode<4;mode++) {
        const int runs=mode&1 ? 30 : 120;
        clock_t start=clock();
        for (int i=0;i<runs;i++) {
            lm.position=6500+10*i;
            contrast_expose(true);
            if (mode&1) memset(texture_ready,0,sizeof(texture_ready));
            if (mode>=2) {phase(0);phase(1);}
            measure();
            // Keep every simulated register and DMA store visible to the benchmark.
            __asm__ volatile("" ::: "memory");
            if (dump) {
                fwrite(af(0),1,0x4000,stdout);
                fwrite(tiles,1,sizeof(tiles),stdout);
            }
        }
        fprintf(stderr,"36 windows + 345 tiles%s, %s: %.3f us/tick\n",
                mode>=2?" + 2 PBLM grids":"",mode&1?"cold":"warm",
                1e6*(clock()-start)/CLOCKS_PER_SEC/runs);
    }
    free(panel_ddr);
    return 0;
}
