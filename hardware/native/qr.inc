// SPDX-License-Identifier: GPL-2.0-or-later
// Blank virtual camera input. 1002 +0x2189a0 hands the current luminance
// plane to qrRead; +0x3e0000 reads exactly 1600 x 804 bytes from it.
#define FP2_QR_BYTES (1600*804)
#define FP2_QR_BASE 0x40622e600ULL
#define FP2_QR_STEP 0x271c80u

// No physical imager refills these slots. Remove only this exact uploaded
// plane; if firmware has reused a slot, leave all its new bytes intact.
static void qr_clear(const uint8_t *frame)
{
    for (unsigned i=0; i<6; i++) {
        uint64_t offset=FP2_QR_BASE-0x400000000ULL+i*FP2_QR_STEP;
        if (offset+FP2_QR_BYTES>memory_region_size(panel_ddr)) continue;
        uint8_t *slot=(uint8_t *)memory_region_get_ram_ptr(panel_ddr)+offset;
        if (memcmp(slot,frame,FP2_QR_BYTES)==0) {
            memset(slot,0,FP2_QR_BYTES);
            memory_region_set_dirty(panel_ddr,offset,FP2_QR_BYTES);
        }
    }
}

static void qr_tick(int64_t now)
{
    static bool active, loaded;
    static uint8_t frame[FP2_QR_BYTES];
    static int64_t poll_at;
    static ino_t inode;
    static uint64_t previous;
    if (ack_fd<0 || !linux_ddr || !panel_ddr) return;
    const uint8_t *ram=memory_region_get_ram_ptr(linux_ddr);
    bool scan=ldq_le_p(ram+0x174f5168)==0x4d34ef100ULL;
    if (scan!=active) {
        if (loaded) qr_clear(frame);
        active=scan;
        loaded=false;
        poll_at=0;
        previous=0;
        if (scan) g_file_set_contents("qr.active","1",1,NULL);
        else {
            unlink("qr.active");
            unlink("qr.frame");
        }
    }
    if (!active) return;
    if (now>=poll_at) {
        poll_at=now+50000000;
        // The bridge publishes a complete plane by atomic rename.
        struct stat st;
        if (lstat("qr.frame",&st)!=0 || !S_ISREG(st.st_mode) ||
            st.st_size!=sizeof(frame)) {
            if (loaded) qr_clear(frame);
            loaded=false;
        } else if (!loaded || st.st_ino!=inode) {
            if (loaded) qr_clear(frame);
            int fd=open("qr.frame",O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
            loaded=fd>=0 && fstat(fd,&st)==0 && S_ISREG(st.st_mode)
                && st.st_size==sizeof(frame)
                && read(fd,frame,sizeof(frame))==sizeof(frame);
            if (fd>=0) close(fd);
            if (loaded) inode=st.st_ino;
            previous=0;
        }
    }
    if (!loaded) return;
    const uint8_t *plane=ram+0x17463510;
    uint64_t dst=ldq_le_p(plane+8);
    // Only the six measured 1002 live-view slots are valid DMA targets.
    uint64_t slot=dst-FP2_QR_BASE;
    if (ldl_le_p(plane+4)!=1 || slot>=6ULL*FP2_QR_STEP ||
        slot%FP2_QR_STEP || previous==dst) return;
    uint64_t offset=dst-0x400000000ULL;
    if (offset+sizeof(frame)>memory_region_size(panel_ddr)) return;
    memcpy((uint8_t *)memory_region_get_ram_ptr(panel_ddr)+offset,frame,sizeof(frame));
    memory_region_set_dirty(panel_ddr,offset,sizeof(frame));
    previous=dst;
}
