// SPDX-License-Identifier: GPL-2.0-or-later
// FP2 1.01 / 1002 virtual battery-backed attribute memory. A physical
// eMMC writeback normally requires the camera's own shutdown sequence.
// The boot read is CMD18 sector 0x07d64000 -> 0x400d00c00. Firmware
// initializes the attributes at +0x418970, then selects a working bank.
// Never restore instruction pages, transient UI state or adjacent logs.
#define FP2_ATTR_SIZE 0x35f0

static bool settings_valid(const uint8_t *p)
{
    if (ldl_le_p(p+0x2b50)!=0x20260014) return false;
    for (unsigned i=0;i<6;i++) {
        if (ldl_le_p(p+0x608*i)!=i+1) return false;
    }
    uint32_t language=ldl_le_p(p+0x332c);
    return language>=1 && language<=16;
}

// The first viewfinder scan may precede the first settings tick.
// A profile-less Studio session uses firmware defaults once checked.
static bool settings_ready;
static void settings_tick(void)
{
    static bool disabled;
    static uint8_t saved[FP2_ATTR_SIZE], pending[FP2_ATTR_SIZE];
    static bool have_pending;
    if (disabled || !panel_ddr || !linux_ddr) return;
    const uint8_t *control=memory_region_get_ram_ptr(linux_ddr);
    if (ldq_le_p(control+0x174f43b8)!=0x400d00c00ULL) return;
    uint8_t *attr=(uint8_t *)memory_region_get_ram_ptr(panel_ddr)+0xd00c00;
    if (!settings_valid(attr)) return;
    if (!settings_ready) {
        // Only Studio sessions explicitly staging an input file opt in.
        int fd=open("settings.in",O_RDONLY|O_NOFOLLOW);
        if (fd<0) {
            settings_ready=disabled=true;
            return;
        }
        ssize_t n=read(fd,saved,sizeof(saved));
        close(fd);
        if (n==sizeof(saved) && settings_valid(saved)) {
            memcpy(attr,saved,sizeof(saved));
            memory_region_set_dirty(panel_ddr,0xd00c00,sizeof(saved));
        } else {
            memcpy(saved,attr,sizeof(saved));
        }
        settings_ready=true;
        return;
    }
    // A vCPU can continue updating attributes while the I/O thread is
    // publishing them. Observe an unchanged snapshot on two separate ticks.
    // Publish and acknowledge exactly the same bytes, never re-read guest
    // memory after the potentially blocking filesystem call.
    if (!memcmp(saved,attr,sizeof(saved))) {
        have_pending=false;
        return;
    }
    if (!have_pending || memcmp(pending,attr,sizeof(pending))) {
        memcpy(pending,attr,sizeof(pending));
        have_pending=settings_valid(pending);
        return;
    }
    if (g_file_set_contents("settings.out",(const char *)pending,sizeof(pending),NULL)) {
        memcpy(saved,pending,sizeof(saved));
        have_pending=false;
    }
}
