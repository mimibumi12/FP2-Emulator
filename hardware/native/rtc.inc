// SPDX-License-Identifier: GPL-2.0-or-later
// FP2 Studio I2C1, slave 0x32. Model only the transfers observed with
// 1002: status/config, and seven BCD calendar bytes beginning at 0x10.
// The camera applies its own time zone and summer-time settings.
static struct {
    uint8_t tx[16], rx[16], registers[256], pointer;
    unsigned written, remaining, index;
    bool initialized, overflow;
    int64_t offset;
} fp_rtc;

static uint8_t rtc_bcd(int value)
{
    return (value / 10) * 16 + value % 10;
}

static int rtc_decimal(uint8_t b)
{
    return ((b & 15) > 9 || (b >> 4) > 9) ? -1 : (b >> 4) * 10 + (b & 15);
}

static void rtc_init_calendar(void)
{
    const char *path = getenv("FP2_RTC_FILE");
    char text[32] = { 0 };
    fp_rtc.initialized = true;
    fp_rtc.registers[0x1f] = 0x33; // configuration written by 1.01
    if (!path || !*path) {
        return;
    }
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) {
        return;
    }
    ssize_t count = read(fd, text, sizeof(text)-1);
    close(fd);
    if (count <= 1 || count >= sizeof(text)-1 || text[count-1] != '\n') {
        return;
    }
    char *end;
    int64_t delta = g_ascii_strtoll(text, &end, 10);
    // Accept only offsets representing years encodable by this calendar.
    if (end == text+count-1 && delta > -3155760000LL && delta < 3155760000LL) {
        int64_t stamp = g_get_real_time()/G_USEC_PER_SEC + delta;
        if (stamp >= 946684800 && stamp < 4102444800LL) {
            fp_rtc.offset = delta;
        }
    }
}

static void rtc_snapshot(void)
{
    // Latch a single instant across all seven bytes, even at midnight.
    int64_t stamp = g_get_real_time()/G_USEC_PER_SEC + fp_rtc.offset;
    GDateTime *t = g_date_time_new_from_unix_utc(stamp);
    uint8_t *p = fp_rtc.registers + 0x10;
    p[0] = rtc_bcd(g_date_time_get_second(t));
    p[1] = rtc_bcd(g_date_time_get_minute(t));
    p[2] = rtc_bcd(g_date_time_get_hour(t));
    p[3] = 1u << (g_date_time_get_day_of_week(t) % 7);
    p[4] = rtc_bcd(g_date_time_get_day_of_month(t));
    p[5] = rtc_bcd(g_date_time_get_month(t));
    p[6] = rtc_bcd(g_date_time_get_year(t) % 100);
    g_date_time_unref(t);
}

static bool rtc_set_calendar(const uint8_t *p)
{
    int year = rtc_decimal(p[6]), month = rtc_decimal(p[5]), day = rtc_decimal(p[4]);
    int hour = rtc_decimal(p[2]), minute = rtc_decimal(p[1]), second = rtc_decimal(p[0]);
    // Cold initialization includes an invalid 0xa0 year. Never persist it.
    if (year < 0 || month < 1 || month > 12 || day < 1 || day > 31 ||
        hour < 0 || hour > 23 || minute < 0 || minute > 59 || second < 0 || second > 59) {
        return false;
    }
    GDateTime *t = g_date_time_new_utc(2000+year, month, day, hour, minute, second);
    if (!t) {
        return false;
    }
    int64_t delta = g_date_time_to_unix(t) - g_get_real_time()/G_USEC_PER_SEC;
    g_date_time_unref(t);
    const char *path = getenv("FP2_RTC_FILE");
    if (path && *path && delta != fp_rtc.offset) {
        char text[32];
        int len = snprintf(text, sizeof(text), "%" PRId64 "\n", delta);
        if (!g_file_set_contents(path, text, len, NULL)) {
            g_file_set_contents("storage.warning", "无法保存相机时钟，请检查设置目录。", -1, NULL);
            return false;
        }
    }
    fp_rtc.offset = delta;
    return true;
}

static bool rtc_transfer(const uint8_t *regs)
{
    unsigned n = fp_rtc.written;
    fp_rtc.written = 0;
    fp_rtc.remaining = 0;
    if (fp_rtc.overflow || ldl_le_p(regs + 8) != 0x32 || !getenv("FP2_RTC_FILE")) {
        fp_rtc.overflow = false;
        return false;
    }
    if (!fp_rtc.initialized) {
        rtc_init_calendar();
    }
    if (ldl_le_p(regs) & 1) {
        unsigned count = ldl_le_p(regs + 0x14);
        if (!count || count > sizeof(fp_rtc.rx) || count + fp_rtc.pointer > 256) {
            return false;
        }
        rtc_snapshot();
        memcpy(fp_rtc.rx, fp_rtc.registers + fp_rtc.pointer, count);
        fp_rtc.index = 0;
        fp_rtc.remaining = count;
        fp_rtc.pointer += count;
        return true;
    }
    if (!n) {
        return false;
    }
    fp_rtc.pointer = fp_rtc.tx[0];
    if (n == 1) {
        return true;
    }
    if (fp_rtc.pointer == 0x10 && n == 8) {
        return rtc_set_calendar(fp_rtc.tx + 1);
    }
    if (n == 2 && ((fp_rtc.pointer >= 0x1d && fp_rtc.pointer <= 0x1f) ||
                   fp_rtc.pointer == 0x30)) {
        fp_rtc.registers[fp_rtc.pointer] = fp_rtc.tx[1];
        return true;
    }
    return false;
}
