// FP2 1.01, 1002: AudioSE +29e630 selects one of seven mono PCM buffers
// (+29ef30), then arms HDMAC2 channels 2/3 into the same I2S FIFO. Preserve
// their alternating deadlines. Only the first block of a known sound is
// announced to Studio. No guest-supplied pointer is exported or followed.
static int64_t speaker_end;
static struct {
    uint32_t serial;
    uint8_t effects[8][2];
    uint8_t rec;
    bool notify, changed;
} speaker={.changed=true};

static void speaker_publish(void)
{
    if (ack_fd<0 || !panel_ddr || !linux_ddr) return;
    const uint8_t *ram=memory_region_get_ram_ptr(linux_ddr);
    if (ldq_le_p(ram+0x174f43b8)!=0x400d00c00ULL) return;
    const uint8_t *attr=(uint8_t *)memory_region_get_ram_ptr(panel_ddr)+0xd00c00;
    // The Studio recorder has no guest REC transaction. Read the original
    // effective level as computed by +439c70 (zero if either gain is off).
    unsigned master=ldl_le_p(attr+0x32a0), rec=ldl_le_p(attr+0x32a8);
    unsigned level=master && master<=5 && rec && rec<=4 ? master*4+rec : 0;
    // CINE > Tally Lamp > REC Notification. Only +3294 changed in
    // both directions when toggled with the original menu.
    bool notify=ldl_le_p(attr+0x3294)==1;
    if (!speaker.changed && level==speaker.rec && notify==speaker.notify) return;
    speaker.rec=level;
    speaker.notify=notify;
    uint8_t buf[22];
    stl_le_p(buf,speaker.serial);
    buf[4]=speaker.rec;
    memcpy(buf+5,speaker.effects,sizeof(speaker.effects));
    buf[21]=notify;
    if (g_file_set_contents("speaker.state",(char *)buf,sizeof(buf),NULL))
        speaker.changed=false;
}

static void speaker_block(const uint8_t *r)
{
    if (ack_fd<0 || !linux_ddr || ldl_le_p(r)!=0x890000ff ||
        ldl_le_p(r+4)!=0x29188800 || ldl_le_p(r+24)!=0x0e20203c ||
        ldl_le_p(r+20) || ldl_le_p(r+28)) return;
    const uint8_t *ram=memory_region_get_ram_ptr(linux_ddr);
    uint32_t src=ldl_le_p(r+16);
    for (unsigned i=0;i<7;i++) {
        if (ldq_le_p(ram+0x1329f068+8*i)!=0x400000000ULL+src) continue;
        // +296e40 latches the firmware's combined volume for this transfer.
        unsigned level=ldl_le_p(ram+0x1702b8a8);
        if (level>24) return;
        if (unlikely(af_trace!=NULL)) { af_log("sound %u %u",i,level); fflush(af_trace); }
        uint8_t *event=speaker.effects[speaker.serial++%8];
        event[0]=i;
        event[1]=level;
        speaker.changed=true;
        speaker_publish();
        return;
    }
}
