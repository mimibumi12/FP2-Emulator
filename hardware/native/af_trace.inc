// SPDX-License-Identifier: GPL-2.0-or-later
// Passive 1.01/1002 observations in the private boot directory. Columns
// begin with host monotonic ns, guest virtual ns and event name. Neither
// this file nor the companion's mode log is opened on normal launches.
static FILE *af_trace;
static unsigned af_packet, af_trace_green;

static void af_trace_init(void)
{
    const char *enabled=getenv("FP2_AF_TRACE");
    if (enabled && !strcmp(enabled,"1"))
        af_trace=fopen("af.trace","wx");
}

static void af_log(const char *format, ...) G_GNUC_PRINTF(1,2);
static void af_log(const char *format, ...)
{
    va_list ap;
    fprintf(af_trace,"%" PRId64 " %" PRId64 " ",
            (int64_t)g_get_monotonic_time()*1000,
            qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    va_start(ap,format);
    vfprintf(af_trace,format,ap);
    va_end(ap);
    fputc('\n',af_trace);
}

static void af_trace_contacts(uint16_t keys)
{
    static unsigned previous,debounce,dispatched;
    unsigned half=(keys>>9)&1;
    if (half!=previous) {
        previous=half;
        af_log("contact %u",half);
        fflush(af_trace);
    }
    if (!linux_ddr) return;
    const uint8_t *ram=memory_region_get_ram_ptr(linux_ddr);
    unsigned d=ldl_le_p(ram+0x1748cb18), s=ldl_le_p(ram+0x174f51a0);
    if (d!=debounce || s!=dispatched) {
        af_log("key %u %u",d,s);
        debounce=d;
        dispatched=s;
    }
}

// Match the lens_device.py decoder; extended and subcommand 02 packets
// do not put the target in the same place. Keep the mode and raw fields.
static void af_trace_request(const uint8_t *frame, unsigned mode)
{
    unsigned cmd=frame[6], n=frame[16];
    const uint8_t *tx=frame+17;
    int target=-1;
    if (cmd==9) {
        ++af_packet;
        if (n>=3 && (frame[11]&7)==2) target=lduw_be_p(tx);
        else if (n>=3 && (frame[7]&1) && tx[0]==2) target=lduw_be_p(tx+1);
    } else if ((cmd==6 || cmd==7) && frame[7]==2) {
        target=lduw_be_p(frame+8);
    } else return;
    af_log("tx %u %u %u %d %u %u %u %u %u",af_packet,cmd,mode,target,
           frame[7],frame[11],n,ldl_be_p(tx),ldl_be_p(tx+4));
}

static void af_trace_reply(unsigned cmd, const uint8_t *state, const uint8_t *rx)
{
    unsigned pos=lduw_be_p(state+5);
    static unsigned previous;
    bool changed=previous!=pos;
    previous=pos;
    if (cmd==9 && state[4]==50) {
        af_log("rx %u %u %u %u %u %u %u %u %u %u %u %u %u %u",
               af_packet,pos,lduw_be_p(state+7),lduw_be_p(state),lduw_be_p(state+2),
               lduw_be_p(rx+16),ldl_be_p(rx+18),!(rx[38]&1),
               lduw_be_p(rx),lduw_be_p(rx+2),lduw_be_p(rx+4),lduw_be_p(rx+6),
               lduw_be_p(rx+8),lduw_be_p(rx+10));
    } else if (changed || cmd==9) {
        af_log("position %u %u %u %u",af_packet,cmd,pos,lduw_be_p(state+2));
    }
}

// Actual enable and colour writes, before the display scanout samples
// them. A preloaded colour alone is not a visible frame.
static void af_trace_disp(unsigned reg, const uint32_t *regs)
{
    static unsigned previous;
    if (reg!=0x5b08 && reg!=0x5b10 && reg!=0x5b20 && reg!=0x5b24 &&
        !(reg>=0x5980 && reg<0x5a00)) return;
    unsigned green=0;
    if (regs[0x5b08/4]==0x66dd66 &&
        (regs[0x5b20/4] || regs[0x5b24/4])) green=1;
    uint32_t mask=regs[0x5b10/4];
    for (unsigned i=0;mask;mask>>=1,i++)
        if ((mask&1) && regs[0x5980/4+i]==0x66dd66) green|=2;
    if (green!=previous) {
        af_log("disp %u %u",green,reg);
        previous=green;
    }
}
