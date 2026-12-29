// Exercise the live settings writer with a guest update during publication.
// Run inside a private directory containing an empty settings.in.
#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static uint8_t *panel_ddr, *linux_ddr;
#define memory_region_get_ram_ptr(p) (p)
#define memory_region_set_dirty(...) ((void)0)
static uint32_t ldl_le_p(const void *p) { uint32_t v; memcpy(&v,p,4); return v; }
static uint64_t ldq_le_p(const void *p) { uint64_t v; memcpy(&v,p,8); return v; }
static bool g_file_set_contents(const char *,const char *,size_t,void *);
#include "settings.inc"

static unsigned writes;
static uint8_t published[FP2_ATTR_SIZE];
static bool g_file_set_contents(const char *file,const char *data,size_t n,void *error)
{
    assert(n==sizeof(published));
    memcpy(published,data,n);
    if (++writes==1) panel_ddr[0xd00c00+0x2c4c]=1;
    return true;
}

int main(void)
{
    linux_ddr=calloc(1,0x174f43b8+8);
    panel_ddr=calloc(1,0xd00c00+FP2_ATTR_SIZE);
    assert(linux_ddr && panel_ddr);
    memcpy(linux_ddr+0x174f43b8,&(uint64_t){0x400d00c00ULL},8);
    uint8_t *attr=panel_ddr+0xd00c00;
    memcpy(attr+0x2b50,&(uint32_t){0x20260014},4);
    for (int i=0;i<6;i++) attr[0x608*i]=i+1;
    attr[0x332c]=1;
    settings_tick();
    attr[0x2e30]=2;
    for (int i=0;i<6;i++) settings_tick();
    assert(writes==2 && published[0x2c4c]==1 && published[0x2e30]==2);
    attr[0x2e30]=3;
    settings_tick();
    attr[0x2e30]=2;
    settings_tick();
    assert(writes==2);
    free(panel_ddr);
    free(linux_ddr);
}
