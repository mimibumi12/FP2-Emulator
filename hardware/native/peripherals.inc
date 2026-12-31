// SPDX-License-Identifier: GPL-2.0-or-later
#include "hw/irq.h"
#include "hw/sd/sd.h"
#include "mailbox.inc"
#include "wire.inc"
#include "af_trace.inc"

static QEMUTimer *arm_poll;
static qemu_irq transfer_irq, ready_irq, rx_event_irq;
static uint32_t previous_ready, previous_transfer, previous_rx_event;
// USIO7: 1.01 uses one-byte exchanges in normal mode. The update
// driver (+25a590/+25a300) clocks four bytes at a time via the same
// data register. Keep the wire byte-serial: a queued word is not a
// completed transfer until RX has actually shifted each byte.
static struct {
    uint8_t tx[4], rx[4], count, sent, received, read;
    uint8_t pending;
} csio7;
static uint8_t link_control;
static uint32_t csio7_ready_at_clock;
static bool csio7_sample_due;
static uint32_t exiu_pending;
// Passive configuration registers. No bus transaction is sent to the host.
typedef struct {
    const char *label;
    hwaddr base;
    uint8_t *bytes;
    unsigned int events;
    hwaddr previous;
    unsigned int repeats;
    qemu_irq irq;
    QEMUTimer *transfer;
    QEMUTimer *uart_done;
    bool uart_busy;
    MemoryRegion region;
} FP2Bank;
static FP2Bank *usio7;
static void tx_update(FP2Bank *bank);

static void csio7_pump(void)
{
    if (!wire || !usio7) return;
    uint32_t reply=wire_read(duplex);
    if (reply!=previous_transfer) {
        previous_transfer=reply;
        if (csio7.pending && (link_control&2) &&
            csio7.received+csio7.pending<=sizeof(csio7.rx)) {
            uint32_t bytes=csio7.pending==4 ? wire_read(sub_word) : wire_read(sub_byte);
            for (unsigned i=0;i<csio7.pending;i++,bytes>>=8)
                csio7.rx[csio7.received++]=bytes&255;
            qemu_set_irq(transfer_irq,(link_control&16)!=0);
        }
        csio7.pending=0;
    }
    // The driver enqueues all TDR bytes before setting SCR.TBIE. Publish
    // those clocks together, so one word does not cost four host quanta.
    if ((link_control&5)==5 && csio7.sent<csio7.count &&
        !csio7.pending && wire_read(armed) && wire_read(spi_enabled) &&
        wire_read(transactions)==reply) {
        unsigned n=csio7.count-csio7.sent==4 ? 4 : 1;
        uint32_t bytes=csio7.tx[csio7.sent];
        if (n==4) {
            // A peer preloading its FIFO for the old frame can still have
            // PE2 asserted. Do not clock the next frame until the RX CPU
            // has actually sampled its PA4 assertion and raised PE2.
            uint32_t epoch=wire_read(requests);
            if ((epoch&1) || wire_read(rx_request_sampled)!=epoch) return;
            uint32_t ready=wire_read(ready_edges);
            if (!(ready&1) || !wire_read(armed)) return;
            bytes=ldl_le_p(csio7.tx);
            csio7_ready_at_clock=ready;
            csio7_sample_due=true;
        }
        wire_set(arm_word,bytes);
        wire_set(arm_byte,bytes>>(8*(n-1)));
        wire_set(clocks,n);
        csio7.sent+=n;
        csio7.pending=n;
        wire_set(transactions,reply+n);
    }
    // TX-end fires only after all clocks and the final RX byte. In
    // burst mode the linked clocks, not the stand-alone UART sink,
    // determine the end of the transfer.
    if (csio7.count>1 && csio7.received==csio7.count && usio7->uart_busy) {
        timer_del(usio7->uart_done);
        usio7->uart_busy=false;
    }
    if (usio7->uart_done && csio7.count && !usio7->uart_busy)
        tx_update(usio7);
}
#include "dce.inc"
#include "b2r.inc"
static struct {
    uint64_t y,c;
    unsigned pitch,w,h;
} jpeg_last;
static unsigned playback_revision;
#include "rsz.inc"
#include "r2y.inc"
#include "sensor.inc"
#include "vip.inc"

static FP2Bank *pmc_adc;
static QEMUTimer *adc_done;
static uint16_t virtual_keys;
static unsigned next_key;
static uint8_t front_dial, rear_dial;
static int mode_switch=-1;
static int key_fd=-1, ack_fd=-1, half_fd=-1;
static bool studio_ready;
static int64_t input_due, scanout_at, settle_ns;
static int64_t repeat_due;
static uint32_t button_mask;
static int64_t press_end, fast_due;

// The live shutter's first detent is a level, independent of the button
// queue. Like a queued 'h', a short press spans 115 ms of virtual time.
// A full press closes both contacts even if the pointer was released
// before the queued 's' reached the board.
static bool af_switch,half_pressed;
static uint16_t shutter_contacts(uint16_t pins)
{
    const uint16_t half=1u<<9, full=1u<<10;
    static int64_t release_at;
    if (pins & full) pins|=half;
    if (half_fd<0) return pins;

    uint8_t sample[2];
    bool down=pread(half_fd,sample,sizeof(sample),0)==1 && sample[0]==1;
    if (down && !half_pressed)
        release_at=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+115000000;
    half_pressed=down;
    if (half_pressed || (release_at && qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)<release_at))
        pins|=half;
    else
        release_at=0;
    if (unlikely(af_trace!=NULL)) af_trace_contacts(pins);
    return pins;
}

// 1.01 exposes separate debounced and last-dispatched states. Release
// after debounce and allow both state machines to reset before the next
// press. Ignore the latched CINE bit and unrelated controls.
static uint32_t button_state(unsigned offset)
{
    const uint8_t *ram=memory_region_get_ram_ptr(linux_ddr);
    return ldl_le_p(ram+offset);
}

static bool button_released(void)
{
    return linux_ddr && !(button_state(0x1748cb18)&button_mask) &&
           !(button_state(0x174f51a0)&button_mask);
}
typedef enum { SINGLE, VERTICAL, MENU_KEY, REAR, FRONT } RepeatGroup;
static RepeatGroup repeat_group;
static RepeatGroup control_group(char code)
{
    switch (code) {
    case 'u': case 'd': return VERTICAL;
    case 'U': case 'D': return REAR;
    case 'L': case 'R': return FRONT;
    case 'm': return MENU_KEY;
    default: return SINGLE;
    }
}

// Only a changed OSD can bring the repeat deadline forward. A timeout
// still releases disabled keys and moves at the end of a list.
static void key_scanout(int64_t now)
{
    bool dial=repeat_group==REAR || repeat_group==FRONT;
    if (!scanout_at || now<scanout_at+(dial?10000000:30000000)) return;
    if (dial) {
        repeat_due=MIN(input_due,now);
        input_due=MIN(input_due,MAX(scanout_at+165000000,repeat_due));
    } else {
        input_due=MIN(input_due,MAX(scanout_at+250000000,now+settle_ns));
        repeat_due=input_due;
        if (repeat_group==MENU_KEY) repeat_due=MIN(input_due,now+60000000);
        if (repeat_group==VERTICAL) repeat_due=MIN(input_due,now+6000000);
        if (button_mask) {
            fast_due=now+(repeat_group==MENU_KEY?105000000:
                         button_mask==1?145000000:55000000);
        }
    }
    scanout_at=0;
}
static int64_t pending_menu;
static bool viewfinder_wait;
static void check_viewfinder(int64_t now)
{
    if (!pending_menu || now-pending_menu < 1800000000LL || !linux_ddr) return;
    pending_menu=0;
    // A frozen menu is not detected by lack of changing pixels alone.
    // On 1002, require a MENU request, no subsequent OSD, both SG clocks
    // stopped and a live-view callback still waiting for the next frame.
    const uint8_t *ram=memory_region_get_ram_ptr(linux_ddr);
    if (sensor_sync[0].active || sensor_sync[1].active ||
        ldq_le_p(ram+0x174f5168)!=0x4d355e400ULL) return;
    uint64_t handler=ldq_le_p(ram+0x17843618);
    if (handler!=0x4d3573f50ULL && handler!=0x4d3575d10ULL) return;
    viewfinder_wait=g_file_set_contents("viewfinder.wait","1",1,NULL);
}
static void key_consumed(void)
{
    if (ack_fd>=0) {
        uint32_t offset=cpu_to_le32(next_key);
        if (pwrite(ack_fd,&offset,sizeof(offset),0)!=sizeof(offset)) {
            close(ack_fd);
            ack_fd=-1;
        }
    }
}
static QEMUTimer *key_timer;
static const char *key_seq;
#include "settings.inc"
#include "qr.inc"
#include "jpeg.inc"
// The SDHCI insertion signal alone does not wake SDMONIT. The EXS
// interrupt routed to INTID 242 reports removal on bit 0, insertion on
// bit 1. 1002 +0x3b060 reads and acknowledges the latched bits.
static SDBus *slot_bus;
static bool slot_present;
static FP2Bank *exs_int;
static qemu_irq slot_irq;

static void slot_scan(void)
{
    bool present=sdbus_get_inserted(slot_bus);
    if (present!=slot_present) {
        slot_present=present;
        uint32_t status=ldl_le_p(exs_int->bytes) | (present?2u:1u);
        stl_le_p(exs_int->bytes,status);
        qemu_irq_raise(slot_irq);
    }
    // Observe the stock monitor (1002 +0x40d020), never modify its state.
    if (ack_fd>=0 && linux_ddr) {
        static uint8_t last;
        uint8_t state=button_state(0x174f41d8);
        if (state!=last && g_file_set_contents("sd.state",(char *)&state,1,NULL))
            last=state;
    }
}

#include "beep.inc"

static void key_event(void *opaque)
{
    int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    if (getenv("FP2_AFTER_LINUX") && !linux_ack_seen) {
        timer_mod(key_timer,now+250000000);
        return;
    }
    if (key_fd>=0) settings_tick();
    speaker_publish();
    if (slot_bus) slot_scan();
    qr_tick(now);
    if (ack_fd>=0) check_viewfinder(now);
    if (virtual_keys && button_mask && now<press_end &&
        !(linux_ddr && (button_state(0x1748cb18)&button_mask))) {
        timer_mod(key_timer,MIN(now+3000000,press_end));
        return;
    }
    if (!virtual_keys && fast_due && now>=fast_due && button_released()) {
        // Only the main menu can relax the transition guard. Dialogs,
        // live view and other firmware layouts keep the usual timeout.
        if (button_state(0x174f5168)==0xd347f2e0 &&
            button_state(0x1703f1bc)==3) {
            repeat_due=input_due=now;
        }
        fast_due=0;
    }
    if (!virtual_keys && button_mask && now<press_end+120000000 &&
        !button_released()) {
        timer_mod(key_timer,now+4000000);
        return;
    }
    // Leave time for the new page to finish installing its key handler. Do not
    // require a frame for a disabled option or a key at the end of a list.
    if (!virtual_keys && now<repeat_due) {
        timer_mod(key_timer,MIN(now+4000000,repeat_due));
        return;
    }
    char pin=0;
    if (!virtual_keys && key_fd>=0) {
        char keys[6];
        ssize_t count=pread(key_fd,keys,sizeof(keys),next_key);
        if (count>0) {
            char ch=keys[0];
            // A fresh screen allows another input on the same control.
            // Changing controls still needs the full page transition time:
            // a visible dialog in 1002 may not have installed its handler.
            RepeatGroup group=control_group(ch);
            if (now<input_due && (group==SINGLE || group!=repeat_group)) {
                timer_mod(key_timer,MIN(now+10000000,input_due));
                return;
            }
            repeat_group=group;
            fast_due=button_mask=0;
            next_key++;
            if (ch && strchr("LRUD",ch)) {
                // A fast spin advances a hardware counter between scans.
                // Preserve all counts, never combine opposite turns or keys.
                unsigned ticks=1;
                while (ticks<count && keys[ticks]==ch) ticks++;
                if (ticks>3) ticks-=2;
                else ticks=1;
                next_key+=ticks-1;
                key_consumed();
                if (ch=='L') front_dial+=ticks;
                if (ch=='R') front_dial-=ticks;
                if (ch=='U') rear_dial+=2*ticks;
                if (ch=='D') rear_dial-=2*ticks;
                if (ack_fd>=0) {
                    scanout_at=now;
                    // Front dial changes pages. On first use rendering a
                    // page can take longer than the old fixed 165 ms.
                    repeat_due=input_due=now+(repeat_group==FRONT?420000000:220000000);
                }
                timer_mod(key_timer,now+(ack_fd>=0?62000000:165000000));
                return;
            }
            key_consumed();
            if (ch=='X' || ch=='Y') {
                mode_switch=ch=='X';
                timer_mod(key_timer,now+(ack_fd>=0?410000000:100000000));
                return;
            }
            const char *names="mudlroqcvpiasht";
            const char *match=ch?strchr(names,ch):NULL;
            if (match) pin="2435681edcb0a9f"[match-names];
        }
        if (!pin) {
            timer_mod(key_timer,now+(ack_fd>=0?3000000:25000000));
            return;
        }
    }
    if (getenv("FP2_KEY_TRACE") && linux_ddr) {
        const uint8_t *ram=memory_region_get_ram_ptr(linux_ddr);
        fprintf(stderr,"KEY_STATE %04x %08x\n",virtual_keys,ldl_le_p(ram+0x1748cb18));
        fprintf(stderr,"KEY_UI %08x %08x %08x %08x %08x\n",
                ldl_le_p(ram+0x174f51a0),ldl_le_p(ram+0x174f437c),
                ldl_le_p(ram+0x1703eef8),ldl_le_p(ram+0x1703f1bc),
                ldl_le_p(ram+0x174f5168));
    }
    if (virtual_keys) {
        virtual_keys=0;
        int64_t gap=button_mask?12000000:135000000;
        if (key_fd>=0) timer_mod(key_timer,now+(ack_fd>=0?gap:155000000));
        else if (key_seq[next_key]) timer_mod(key_timer,now+1500000000);
    } else {
        int n=g_ascii_xdigit_value(key_fd>=0 ? pin : key_seq[next_key++]);
        if (n<0) return;
        virtual_keys=1u<<n;
        if (ack_fd>=0) {
            if (pin=='2' && !pending_menu) pending_menu=now;
            scanout_at=now;
            // Left/right change whole menu pages and OK can enter a dialog.
            // Repeating these during the transition loses input in 1002.
            bool navigation=pin=='5' || pin=='6' || pin=='8' || pin=='2';
            settle_ns=pin=='2'?280000000:(navigation?185000000:95000000);
            repeat_due=input_due=now+(navigation?540000000:420000000);
            static const uint32_t masks[16]={[2]=64,[3]=8,[4]=16,[5]=4,[6]=2,[8]=1};
            button_mask=masks[n];
            press_end=now+115000000;
        }
        // A stand-alone full press closes both detents at once. Give a
        // fresh AF sweep two switch intervals. A staged press and MF
        // retain the usual pulse. No polling for a successful lock.
        int64_t full_ns=af_switch && !half_pressed ? 840000000 : 420000000;
        int64_t hold=button_mask?30000000:pin=='a'?full_ns:115000000;
        timer_mod(key_timer,now+(ack_fd>=0?hold:135000000));
    }
    fprintf(stderr,"BUTTON %" PRId64 " %04x\n",now,(unsigned)virtual_keys);
}
static void adc_sample(void *opaque)
{
    uint8_t *r=pmc_adc->bytes;
    unsigned mask=ldl_le_p(r);
    if (!(mask&0x200)) return;
    for (unsigned ch=0;ch<8;ch++)
        if (mask&(1u<<ch)) stl_le_p(r+0x10+ch*4,ch==5?1023:ch>=6?513:0);
    static unsigned conversions;
    if (++conversions<=6) fprintf(stderr,"PMC_ADC mask=%02x\n",mask&255);
    stl_le_p(r+12,ldl_le_p(r+12)|2);
    qemu_irq_raise(pmc_adc->irq);
}
static void bank_event(FP2Bank *bank, hwaddr offset, unsigned size, bool write, uint64_t value)
{
    hwaddr addr = bank->base + offset;
    if (bank->previous == addr && !write) {
        bank->repeats++;
        if (bank->repeats == 100000) {
            fprintf(stderr,"FP2_POLL %s\n",bank->label);
            missing(addr,size,false);
        }
    } else {
        bank->previous = addr;
        bank->repeats = 0;
    }
    unsigned limit=wire && bank->base==0xe700070 ? 125 : !strcmp(bank->label,"idmac") ? 350 : g_str_has_prefix(bank->label,"i2c") ? 160 : 20;
    if (bank->events++ < limit) {
        fprintf(stderr,"BANK %s %c %" HWADDR_PRIx " %u %" PRIx64 "\n",
                bank->label,write?'W':'R',addr,size,value);
    }
}
#include "touch.inc"
#include "rtc.inc"
#include "lens.inc"

// 1002 +2de408..44c: the EEF worker configures PWM0 A and an external
// trigger. Without its first compare, +2de72c waits through the next
// shot. IRQ 280 (+43a84 -> +d9df0) dispatches the original callback.
static FP2Bank *exposure_pwm;
static QEMUTimer *exposure_compare;
static void exposure_elapsed(void *opaque)
{
    uint8_t *r=exposure_pwm->bytes;
    uint32_t control=ldl_le_p(r+0x1c);
    if ((control&0x8020)!=0x8020) return;
    stl_le_p(r+0x1c,control|0x10);
    qemu_irq_raise(exposure_pwm->irq);
}

static void exposure_write(uint32_t control)
{
    // Channel A: bit 5 enables the interrupt, bit 4 is the latched
    // compare flag. +da1f4 clears it before calling +2dd330.
    timer_del(exposure_compare);
    qemu_irq_lower(exposure_pwm->irq);
    stl_le_p(exposure_pwm->bytes+0x1c,control&~0x10u);
    unsigned ticks=lduw_le_p(exposure_pwm->bytes+0x14);
    if ((control&0x8030)==0x8030 && ticks) {
        // Estimate from the divider-2 6750 count setup at +2de63c.
        int64_t delay=((uint64_t)ticks*1000000+6749)/6750;
        timer_mod(exposure_compare,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+delay);
    }
}

static uint64_t fp_bank_read(void *opaque,hwaddr offset,unsigned size)
{
    FP2Bank *bank=opaque;
    if (bank==lm.bank && size==4 && offset==0x100) return lm_status();
    if (bank->base==0xe005400 && size==4 && fp_rtc.remaining) {
        if (offset==4) return 0x20;
        if (offset==0xc) {
            fp_rtc.remaining--;
            return fp_rtc.rx[fp_rtc.index++];
        }
    }
    if (bank->base==0xe005000 && size==4 && touch_panel.remaining) {
        if (offset==4) return 0x20; // RX data valid
        if (offset==0xc) return touch_panel.fifo[5-touch_panel.remaining--];
    }
    if (bank==vip && offset==0x10 && size==4) {
        uint32_t status=ldl_le_p(bank->bytes+offset);
        stl_le_p(bank->bytes+offset,0);
        vip_line();
        return status;
    }
    // EXS card detect is active low. The UHS-II probe sees the card
    // present, stable and writable, and no UHS-II capability. Firmware
    // then negotiates UHS-I on the actual SDHCI controller. See the
    // vendor sdhci-milbeaut.c SRS09, SRS11 and SRS48 definitions.
    if (bank->base==0x19828000 && size==4 && slot_present) {
        if (offset==0x224) return 0xb0000;
        if (offset==0x22c) return (ldl_le_p(bank->bytes+offset)&0xffffff)|2;
        if (offset==0x2c0) return ldl_le_p(bank->bytes+offset)&0xffff0000;
    }
    if (getenv("FP2_EMPTY_SLOTS") && bank->base==0x1ba00000 &&
        (offset==0 || offset==4 || offset==8 || offset==12)) {
        uint64_t state=ldn_le_p(bank->bytes+offset,size);
        if (offset<8 && slot_present) return state;
        if ((offset&7)==4) state|=2;
        else if(size==8) state|=1ULL<<33;
        return state;
    }
    if (pmc_adc && bank->base==0xdffa000 && offset==0x834) return 200;
    if (pmc_adc && bank->base==0xe004000 && key_fd>=0) {
        if (offset==0x60) return front_dial;
        if (offset==0) return rear_dial;
    }
    if (pmc_adc && bank->base==0xd151000) {
        if (offset==0x20 && mode_switch>=0)
            return (ldl_le_p(bank->bytes+offset)&~0x30u)|(mode_switch ? 16 : 32);
        if (offset==0x48) {
            static uint64_t samples;
            samples++;
            if (samples==1 || samples%1500==0)
                fprintf(stderr,"KEY_SAMPLES %" PRIu64 " %" PRId64 "\n",samples,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
            return 0xffff & ~shutter_contacts(virtual_keys);
        }
        if (offset==0x5c) return ldl_le_p(bank->bytes+offset)|2;
    }
    if (wire && bank->base==0xdff3000 && offset==8)
        return exiu_pending;
    if (wire && bank->base==0xdff3000 && offset==16)
        return 0;
    if (wire && bank->base==0xdffb000 && offset==0xc) {
        uint32_t pins=ldl_le_p(bank->bytes+offset);
        // Use one atomic observation for level and edge count. The
        // initial line is low and RX increments once per transition.
        uint32_t edges=wire_read(ready_edges);
        uint32_t level=edges&1;
        // RX +384 holds PE2 low for 240 guest loop iterations. The two
        // independently scheduled CPUs can miss the pulse between samples.
        // Preserve the first falling edge since the last burst; consume it
        // once, then sample the live pin again. No edge, no transition.
        if (csio7_sample_due && edges!=csio7_ready_at_clock) {
            csio7_sample_due=false;
            level=0;
        }
        return (pins&~32u)|(level<<5);
    }
    if (wire && bank==usio7) {
        unsigned available=csio7.received-csio7.read;
        // FCR1.FDRQ (+d bit 2) is sampled by +d4d64 before enqueuing
        // the next byte. The TX ISR drains FBYTE2 (+f) through RDR.
        if (offset==13 && size==1)
            return (bank->bytes[13]&~4u)|(csio7.count<sizeof(csio7.tx)?4u:0u);
        if (offset==15) return available;
        if (offset==4 && available) {
            uint8_t value=csio7.rx[csio7.read];
            if (value==0xaa && csio7.tx[csio7.read]==0xaa) wire_count(paired_aa);
            csio7.read++;
            wire_count(arm_received);
            if (available==1) qemu_irq_lower(transfer_irq);
            return value;
        }
    }
    if (g_str_has_prefix(bank->label,"spi") && offset==0x14) {
        // Idle bus, TX consumed immediately, no incoming bytes.
        return (1u<<2)|(1u<<5);
    }
    if (g_str_has_prefix(bank->label,"usio")) {
        // RDRF reflects the unread receive FIFO.
        switch (offset & 15) {
            case 3: return (bank->uart_busy ? 0 : 3) |
                           ((bank==usio7 && csio7.received>csio7.read)?4:0);
            case 12: return (ldn_le_p(bank->bytes+offset,size)&~12u)|0x400;
            case 14: return 0;
        }
    }
    uint64_t value=ldn_le_p(bank->bytes+offset,size);
    bank_event(bank,offset,size,false,value);
    return value;
}
// Only observed panel transactions complete. Unattached devices return NACK.
static void update_i2c(FP2Bank *bus)
{
    uint32_t status=ldl_le_p(bus->bytes+0x10);
    uint32_t mask=ldl_le_p(bus->bytes+0x20);
    qemu_set_irq(bus->irq, (status & ~mask & 0x2ff)!=0);
}
static void i2c_complete(void *opaque)
{
    FP2Bank *bus=opaque;
    bool acknowledged=(bus->base==0xe005000 && touch_transfer(bus->bytes)) ||
                      (bus->base==0xe005400 && rtc_transfer(bus->bytes));
    uint32_t event=acknowledged ? 1 : 4;
    stl_le_p(bus->bytes+0x10,ldl_le_p(bus->bytes+0x10)|event);
    update_i2c(bus);
}
static void i2c_write(FP2Bank *bus,hwaddr off,unsigned size,uint64_t value)
{
    uint8_t *base=bus->bytes;
    uint32_t mask=ldl_le_p(base+0x20);
    if (bus->base==0xe005400) {
        if (off==0 && (value&0x40)) {
            fp_rtc.written=fp_rtc.remaining=0;
            fp_rtc.overflow=false;
        } else if (off==0xc) {
            if (fp_rtc.written<sizeof(fp_rtc.tx)) fp_rtc.tx[fp_rtc.written++]=value;
            else fp_rtc.overflow=true;
        }
    }
    switch (off) {
    case 0:
        if (bus->base==0xe005000 && (value&0x40)) touch_panel.remaining=0;
        stl_le_p(base,value & ~0x40);
        break;
    case 8:
        stl_le_p(base+off,value);
        timer_mod(bus->transfer,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+90000);
        break;
    case 0x10:
        stl_le_p(base+off,ldl_le_p(base+off)&~value);
        break;
    case 0x24:
        stl_le_p(base+0x20,mask & ~value);
        break;
    case 0x28:
        stl_le_p(base+0x20,mask | value);
        break;
    default:
        stn_le_p(base+off,size,value);
    }
    update_i2c(bus);
}
static void tx_update(FP2Bank *bank)
{
    // SCR bits TXE, TBIE and TIE, the FIFO sink drains on a character boundary.
    uint8_t control=bank->bytes[1];
    bool shifting=wire && bank==usio7 &&
        (csio7.pending || csio7.sent<csio7.count);
    qemu_set_irq(bank->irq,!bank->uart_busy && !shifting && (control&1) && (control&12));
}
static void tx_done(void *opaque)
{
    FP2Bank *bank=opaque;
    bank->uart_busy=false;
    tx_update(bank);
}
// Socionext F_EMMC50: indirect PHY access through HRS4.
static void emmc_phy_write(FP2Bank *bank, uint32_t word)
{
    static uint8_t phy[256];
    unsigned index=word&255;
    uint32_t operation=(word>>24)&3;
    word &= ~(1u<<26);
    if (operation==1) {
        phy[index]=(word>>8)&255;
    } else if (operation==2) {
        // The emulated clock has no analog settling interval.
        uint8_t value=phy[index];
        if (index==9) value|=0x80;
        word=(word&~0xff0000u)|((uint32_t)value<<16);
    }
    if (operation==1 || operation==2) word|=1u<<26;
    stl_le_p(bank->bytes+16,word);
}
// 1002 +0xd6890, +0xd6ca0 and M20V HDMAC2 at 0xe120000.
// The virtual input is silent unless a test signal is selected. Never
// open the host microphone or merge the samples with host-encoded movies.
static FP2Bank *audio_dmac, *audio_input;
static qemu_irq audio_irq[4];
static QEMUTimer *audio_timer[4];

static void audio_irq_update(unsigned lane, uint32_t control)
{
    // CI enables the end interrupt. The ISR clears SS before restarting.
    qemu_set_irq(audio_irq[lane],(control & (1u<<19)) &&
                 ((control>>16)&7)==5);
}

// 1.01 1002 +0x292e04, +0x2a5250. Two interleaved 8 KiB blocks per
// period in the 2 MiB capture ring. The HDMAC2 addresses are DDR offsets.
static void audio_capture(unsigned lane, const uint8_t *r)
{
    static unsigned phase[2];
    static bool test;
    uint8_t *cfg=audio_input->bytes;
    uint32_t addr=ldl_le_p(r+24);
    if (ack_fd<0 || !panel_ddr ||
        ldl_le_p(cfg+0x1054)!=0x06000001 || ldl_le_p(cfg+0x1010)!=0x90000000 ||
        ldl_le_p(r)!=(0x830007ffu+(lane<<24)) || ldl_le_p(r+4)!=0x2a188800 ||
        ldl_le_p(r+20) || ldl_le_p(r+28) ||
        addr<0x50504000 || addr>=0x50704000 || (addr&0x3fff)!=lane*0x2000 ||
        addr+0x2000>memory_region_size(panel_ddr)) return;

    if (!lane) {
        struct stat st;
        test=lstat("audio.test",&st)==0 && S_ISREG(st.st_mode) && st.st_size==0;
    }
    uint8_t *dst=(uint8_t *)memory_region_get_ram_ptr(panel_ddr)+addr;
    uint32_t level=test ? (lane ? 0x08000000u : 0x20000000u) : 0;
    // 1 kHz square wave, 48 kHz sample clock. Keep phase across DMA periods.
    for (unsigned i=0;i<2048;i++) {
        stl_le_p(dst+4*i,phase[lane]<24 ? level : 0u-level);
        if (++phase[lane]==48) phase[lane]=0;
    }
    memory_region_set_dirty(panel_ddr,addr,0x2000);
    // +0xd4400 and +0xd4460 read peak latches independently of PCM.
    uint8_t *peak=cfg+0x1058+4*lane;
    if (ldl_le_p(peak)!=level) {
        fprintf(stderr,"AUDIO_DMA %u %08x %08x %08x\n",lane,addr,
                ldl_le_p(dst),ldl_le_p(dst+24*4));
        stl_le_p(peak,level);
    }
}

static void audio_tick(void *opaque)
{
    unsigned lane=GPOINTER_TO_UINT(opaque);
    uint8_t *r=audio_dmac->bytes+0x20140+32*lane;
    uint32_t cmd=ldl_le_p(r);
    if (!(cmd & 0x80000000u)) return;
    if (lane<2) {
        if (ldl_le_p(r+16)!=0xe201038) return;
        audio_capture(lane,r);
    } else {
        if (ldl_le_p(r+24)!=0xe20203c) return;
        speaker_block(r);
    }
    uint32_t control=(ldl_le_p(r+4)&~0x70000u)|0x50000u;
    stl_le_p(r,cmd&0x7fffffff);
    stl_le_p(r+4,control);
    audio_irq_update(lane,control);
}

#include "usb.inc"

static void fp_bank_write(void *opaque,hwaddr offset,uint64_t value,unsigned size)
{
    FP2Bank *bank=opaque;
    if (bank==exs_int && !offset && size==4 && slot_bus) {
        uint32_t status=ldl_le_p(bank->bytes)&~(uint32_t)value;
        stl_le_p(bank->bytes,status);
        if (!status) qemu_irq_lower(slot_irq);
        return;
    }
    if (bank->base==0xf000000) sensor_serial(offset,value);
    if (bank==exposure_pwm && offset==0x1c && size==4) {
        exposure_write(value);
        return;
    }
    if (bank==sensor_regs && offset>=0x26000 && offset<0x27000) {
        unsigned sub=offset&255;
        static unsigned stats_writes;
        if ((sub==0 || sub==4 || sub==0xc0 || sub==0xc4 || sub==0x1c || sub==0x20)
            && stats_writes++<120) fprintf(stderr,"SENSOR write %x=%x\n",
                                           (unsigned)offset,(unsigned)value);
    }
    if (sensor_regs && size==4) {
        if (bank->base==0x16200000) {
            if ((offset==0xc0004 || offset==0xc1004) && !(value&3)) value|=2;
            if ((offset==0x20800 || offset==0x21800) && !(value&0x300)) value|=0x200;
        }
        if (bank->base==0x16300000) {
            unsigned sub=offset&0x7ffff;
            if (sub==0 && !(value&0x300)) value|=0x200;
            if (sub==0x8004 && !(value&3)) value|=2;
            if (!r2y_bank && sub==0x8014) value=ldl_le_p(bank->bytes+offset)&~value;
        }
    }
    // Two processing pipes. The driver stops either pipe then checks both.
    if (sensor_regs && bank->base==0x16200000 && offset>=0x20000 && offset<0x22000 &&
        ((offset&4095)==0xa80 || (offset&4095)==0xc00) && size==4 && !(value&3))
        value|=2;
    // 0xb9524 writes STOP, 0xb9530 waits for idle (2).
    if (sensor_regs && bank->base==0x16300000 && ((offset&0x7ffff)==0x9200 || (offset&0x7ffff)==0x9100) &&
        size==4 && !(value&3)) value|=2;
    if (sensor_regs && bank->base==0x17150000 && offset>=0x10000) {
        if (ldc_timer) ldc_command(bank,offset-0x10000,value);
        static unsigned events;
        if (events++<135) fprintf(stderr,"SENSOR ldc %x=%x\n",(unsigned)offset-0x10000,(unsigned)value);
    }
    if (jpeg_timer && bank->base==0x16e20000 && size==4) jpeg_write(bank,offset,&value);
    if (dce_write(bank,offset,value,size) || b2r_write(bank,offset,value,size) ||
        rsz_write(bank,offset,value,size)) return;
    if (r2y_write(bank,offset,value,size)) return;
    if (pblm_timer && bank==pblm && size==4 && pblm_write(offset,value)) return;
    if (sensor_write(bank,offset,value,size)) return;
    if (bank->base>=0x1e940000 && bank->base<=0x1ea00000 && offset==0x20004 && value==1) value=0;
    if (bank==pmc_adc) {
        if (offset==0 && (value&0x200) && !(ldl_le_p(bank->bytes)&0x200))
            timer_mod(adc_done,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+100000);
        if (offset==12 && !(value&14)) qemu_irq_lower(bank->irq);
    }
    if (bank->base==0x19880000 && size==4) {
        if (!getenv("FP2_SSD")) value=dwc_device_write(bank->bytes,offset,value);
        else if (offset==0xc704) value&=~(1u<<30);
    }
    if (bank->base==0x19810000 && offset==16 && size==4 && getenv("FP2_PHY")) {
        emmc_phy_write(bank,value);
        bank_event(bank,offset,size,true,value);
        return;
    }
    if (wire && bank->base==0xdff3000 && offset==16) {
        exiu_pending&=~value;
        if (!(exiu_pending&16)) qemu_irq_lower(ready_irq);
        if (!(exiu_pending&8)) qemu_irq_lower(rx_event_irq);
    }
    if (wire && bank->base==0xd151000 && offset<0x40 && size==4) {
        uint32_t enables=value>>16;
        uint32_t old=ldl_le_p(bank->bytes+offset);
        value=(old&~enables)|(value&enables);
        if (offset==0x1c && (enables&0x800)) {
            unsigned request=(value>>11)&1;
            if (wire_read(request)!=request) {
                wire_set(request,request);
                wire_count(requests);
            }
        }
    }
    if (wire && bank==usio7) {
        if (offset==1) {
            if ((value&0x80) || !(value&1)) memset(&csio7,0,sizeof(csio7));
            value&=~0x80;
            link_control=value;
            qemu_set_irq(transfer_irq,csio7.received>csio7.read && (value&16));
        } else if (offset==4 && (link_control&1) && csio7.count<sizeof(csio7.tx)) {
            csio7.tx[csio7.count++]=value&255;
        }
    }
    if (bank->transfer) {
        i2c_write(bank,offset,size,value);
        bank_event(bank,offset,size,true,value);
        return;
    }
    if (g_str_has_prefix(bank->label,"usio") && (offset&15)==4) {
        static unsigned sent;
        if (sent++<2048) fprintf(stderr,"USIO %u %02x\n",(unsigned)(bank->base==0xde00000 ? 8 : (bank->base+offset-0xe700000)/16),(unsigned)value&255);
    }
    if (bank->base==0x16000000 && offset>=0x800 && offset<0xc00 && !(offset&255)) {
        // SG has separate command/status encodings. Only the disabled state
        // is established by the stop/get-trigger sequence in the program.
        fprintf(stderr,"SG %u command=%u\n",(unsigned)(offset>>8)-8,(unsigned)(value&3));
        if (getenv("FP2_SG") && !(value&3)) value|=2;
    }
    // Model self-clearing peripheral reset pulses, not completed graphics work.
    if (bank->base==0x1e800000 && (offset==0x24 || offset==0x20004) && value==1) {
        value=0;
    }
    if (g_str_has_prefix(bank->label,"noc-bar")) {
        value &= 0x000f000f;
    }
    stn_le_p(bank->bytes+offset,size,value);
    if (bank==lm.bank && size==4 && offset==0x128) lm.fresh=true;
    if (bank==lm.bank && size==4 && offset==0x130) lm_control(value);
    if (bank==vip && size==4) vip_write(offset,value);
    if (bank==audio_dmac && size==4 && offset>=0x20140 && offset<0x201c0) {
        unsigned lane=(offset-0x20140)/32;
        if ((offset&31)==4) audio_irq_update(lane,value);
        if (!(offset&31)) {
            timer_del(audio_timer[lane]);
            // +2a7200 arms both playback channels before starting I2S.
            // They share the output stream, unlike the stereo input pair.
            const uint8_t *r=bank->bytes+offset;
            bool fifo=lane<2 ? ldl_le_p(r+16)==0xe201038 : ldl_le_p(r+24)==0xe20203c;
            if ((value&0x80000000u) && fifo) {
                int64_t now=qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
                int64_t ns=((value&0xffff)+1)*1000000000ULL/48000;
                if (lane>=2) {
                    now=MAX(now,speaker_end);
                    speaker_end=now+ns;
                }
                timer_mod(audio_timer[lane],now+ns);
            }
        }
    }
    if (bank->uart_done) {
        if (offset==4) {
            uint64_t divisor=lduw_le_p(bank->bytes+6)+1;
            bank->uart_busy=true;
            timer_mod(bank->uart_done,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+divisor*10000/48);
        }
        tx_update(bank);
        if (bank==usio7 && offset==1 && wire) {
            csio7_pump();
            // RX executes its SRAM RSPI poll in another process. Let it
            // clock a queued 4-byte burst inside this I/O slice. A tardy
            // peer still takes the timer path, with IRQ and data pending.
            if (csio7.pending==4) {
                gint64 deadline=g_get_monotonic_time()+64;
                while (wire_read(duplex)==previous_transfer &&
                       g_get_monotonic_time()<deadline) {
                    cpu_relax();
                }
                csio7_pump();
            }
        }
    }
    bank_event(bank,offset,size,true,value);
}
static const MemoryRegionOps fp_bank_ops={
    .read=fp_bank_read,.write=fp_bank_write,.endianness=DEVICE_LITTLE_ENDIAN,
    .valid={.min_access_size=1,.max_access_size=8},
    .impl={.min_access_size=1,.max_access_size=8},
};
static FP2Bank *fp_bank(const char *label,hwaddr base,size_t size)
{
    FP2Bank *bank=g_new0(FP2Bank,1);
    bank->label=label;
    bank->base=base;
    bank->bytes=g_malloc0(size);
    memory_region_init_io(&bank->region,NULL,&fp_bank_ops,bank,label,size);
    memory_region_add_subregion(get_system_memory(),base,&bank->region);
    return bank;
}
static void exposure_pwm_init(DeviceState *ic)
{
    exposure_pwm=fp_bank("pwm",0xe002000,0x1000);
    exposure_pwm->irq=qdev_get_gpio_in(ic,280-32);
    exposure_compare=timer_new_ns(QEMU_CLOCK_VIRTUAL,exposure_elapsed,NULL);
}

static void arm_wire_poll(void *opaque)
{
    // The subcontroller pulses PE1 for a status change. Latch the edge
    // independently of the PE2 serial handshake until EXIU clears it.
    uint32_t events=wire_read(rx_event_pulses);
    if (previous_rx_event!=events) {
        previous_rx_event=events;
        exiu_pending|=8;
        qemu_irq_raise(rx_event_irq);
    }
    uint32_t edges=wire_read(ready_edges);
    if (previous_ready!=edges) {
        bool rising=(uint32_t)(edges-previous_ready)>1 || (edges&1);
        previous_ready=edges;
        wire_set(sampled_ready,edges);
        wire_count(arm_seen);
        if (rising) {
            exiu_pending|=16;
            qemu_irq_raise(ready_irq);
        }
    }
    csio7_pump();
    timer_mod(arm_poll,qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+50000);
}
static void connect_pins(DeviceState *ic)
{
    open_wire();
    fp_bank("pin-lines",0xd151000,0x1000);
    ready_irq=qdev_get_gpio_in(ic,400-32);
    rx_event_irq=qdev_get_gpio_in(ic,399-32);
    transfer_irq=qdev_get_gpio_in(ic,344-32);
    arm_poll=timer_new_ns(QEMU_CLOCK_VIRTUAL,arm_wire_poll,NULL);
    timer_mod(arm_poll,50000);
}
static void fp_devices(DeviceState *ic)
{
    if (getenv("FP2_FABRIC")) {
        // Additional application work areas, Linux memory and IPC buffers.
        add_ram("ddr-lower",0x400000000ULL,0xc0000000ULL);
        add_ram("ddr-linux",0x4e0000000ULL,0x1f000000);
        add_ram("ddr-ipcu",0x4ff000000ULL,0x01000000);
        fp_bank("pmc-control",0xdff4000,0x1000);
        fp_bank("pmc-peripheral",0xdff7800,0x400);
        fp_bank("pmc-config",0xdfff000,0x1000);
        fp_bank("ccu-aux",0xd154000,0x1000);
        lm_init(ic,fp_bank("pmc-aux",0xdff2000,0x1000));
        fp_bank("pmc-pin",0xdff3000,0x1000);
        fp_bank("updown",0xe004000,0xc0);
        fp_bank("usio",0xe700000,0x70);
        FP2Bank *serial7=usio7=fp_bank("usio7",0xe700070,0x10);
        if (getenv("FP2_UART")) {
            serial7->irq=qdev_get_gpio_in(ic,353-32);
            serial7->uart_done=timer_new_ns(QEMU_CLOCK_VIRTUAL,tx_done,serial7);
        }
        fp_bank("pmc-startup",0xdffe000,0x1000);
        // 1002 +0x769580 and +0x43334: the fourth bus is on the PMC.
        const char *bus_names[]={"i2c0","i2c1","i2c2","i2c3"};
        int count=getenv("FP2_PIPE")?4:3;
        for(int i=0;i<count;i++) {
            FP2Bank *bus=fp_bank(bus_names[i],i==3?0xdff7000:0xe005000+i*0x400,0x400);
            if(getenv("FP2_I2C")){
                bus->irq=qdev_get_gpio_in(ic,236+i);
                bus->transfer=timer_new_ns(QEMU_CLOCK_VIRTUAL,i2c_complete,bus);
                stl_le_p(bus->bytes+0x20,0x2ff);
            }
        }
        if (getenv("FP2_USB")) {
            fp_bank("usb-wrapper",0x1ba60000,0x20000);
            // FP2 1.01 DT /soc/usb31@19880000/dwc3@19880000, peripheral mode.
            FP2Bank *dwc=fp_bank("dwc3-peripheral",0x19880000,0x10000);
            // GSNPSID and GCTL reset values from QEMU hw/usb/hcd-dwc3.c.
            // Endpoint counts and PHY type are modelling assumptions.
            if (getenv("FP2_SSD")) {
                // Optional USB host test fixture. DWC31 1.20a host-only
                // capabilities are simulated. MMIO and SPI 185 follow the DT.
                DeviceState *xhci=qdev_new("sysbus-xhci");
                qdev_prop_set_uint32(xhci,"intrs",1);
                SysBusDevice *bus=SYS_BUS_DEVICE(xhci);
                sysbus_realize_and_unref(bus,&error_fatal);
                sysbus_mmio_map_overlap(bus,0,0x19880000,1);
                sysbus_connect_irq(bus,0,qdev_get_gpio_in(ic,185));
                stl_le_p(dwc->bytes+0xc120,0x33310000);
                stl_le_p(dwc->bytes+0xc1a0,0x3132302a);
                stl_le_p(dwc->bytes+0xc140,0x40204049);
            } else {
                dwc_init(dwc,ic);
                // Device role on the M20V USB31 wrapper. The DWC30
                // workaround in the guest requires a different register map.
                stl_le_p(dwc->bytes+0xc120,0x33310000);
                stl_le_p(dwc->bytes+0xc1a0,0x3132302a);
                stl_le_p(dwc->bytes+0xc140,64<<8);  // device, 64-bit RAM bus
                stl_le_p(dwc->bytes+0xc15c,(2048u<<16)|2048u);
                stl_le_p(dwc->bytes+0xc380,2048);
                for (unsigned i=0;i<4;i++) {
                    stl_le_p(dwc->bytes+0xc300+i*4,(i*512u<<16)|512u);
                }
            }
            stl_le_p(dwc->bytes+0xc110,0x30c13004);
            stl_le_p(dwc->bytes+0xc144,1u<<15);  // one IRQ
            stl_le_p(dwc->bytes+0xc14c,(8u<<12)|(4u<<18)|1u|(1u<<2));
            stl_le_p(dwc->bytes+0xc70c,1u<<22);  // DEVCTRLHLT
        }
        if (getenv("FP2_PANEL")) {
            if (!getenv("FP2_COPY")) fp_bank("idmac",0x164d0000,0x1000);
            fp_bank("disp-table",0x16c80000,0x18000);
        }
        fp_bank("noc-lutr",0x14c00000,93*4);
        fp_bank("nic-remap",0x15000000,4);
        if (getenv("FP2_AUX")) {
            FP2Bank *aux=fp_bank("imaging-aux",0x1e800000,0x30000);
            stl_le_p(aux->bytes+12,0x310);
            if (getenv("FP2_DCE")) {
                dce_global=aux;
                dce_work[4]=timer_new_ns(QEMU_CLOCK_VIRTUAL,dce_edge,GUINT_TO_POINTER(4));
                dce_line=qdev_get_gpio_in(ic,149-32);
                fp_bank("ipu-config",0x1ec00000,0x10000);
            }
            if (getenv("FP2_DCE")) for(unsigned i=0;i<4;i++) {
                dce_work[i]=timer_new_ns(QEMU_CLOCK_VIRTUAL,dce_edge,GUINT_TO_POINTER(i));
                FP2Bank *dce=fp_bank("dce",0x1e940000+0x40000*i,0x30000);
                stl_le_p(dce->bytes+0x20000,0x320);
            }
        } else {
            fp_bank("device-id",0x1e80000c,4);
        }
        if (getenv("FP2_UART")) {
            FP2Bank *port=fp_bank("usio-extra",0xde00000,0x10);
            port->irq=qdev_get_gpio_in(ic,354-32);
            port->uart_done=timer_new_ns(QEMU_CLOCK_VIRTUAL,tx_done,port);
        }
        if (getenv("FP2_IMAGING")) {
            sensor_init(ic,fp_bank("im-pro",0x16000000,0x200000));
            FP2Bank *aux_pro=fp_bank("im-pro-aux",0x16200000,0x100000);
            if (sensor_regs) for(int i=0;i<2;i++) {
                stl_le_p(aux_pro->bytes+0x20a80+i*4096,2);
                stl_le_p(aux_pro->bytes+0x20c00+i*4096,2);
            }
            FP2Bank *r2y=fp_bank("im-control",0x16300000,0x100000);
            if (getenv("FP2_R2Y") || getenv("FP2_PIPE")) r2y_init(ic,r2y);
            if (sensor_regs) for(int i=0;i<2;i++) {
                stl_le_p(aux_pro->bytes+0x20800+i*4096,0x200);
                stl_le_p(aux_pro->bytes+0xc0004+i*4096,2);
                uint8_t *pipe=r2y->bytes+i*0x80000;
                stl_le_p(pipe,0x200);
                stl_le_p(pipe+0x8004,2);
                stl_le_p(pipe+0x9100,2);
                stl_le_p(pipe+0x9200,2);
            }
            FP2Bank *out=fp_bank("im-output",0x16400000,0x80000);
            if (getenv("FP2_PIPE")) {
                b2r_init(ic,aux_pro);
                rsz_init(ic,out);
            }
            FP2Bank *ldc=fp_bank("im-aux-15",0x17150000,0x20000);
            if (getenv("FP2_LDC")) {
                ldc_irq=qdev_get_gpio_in(ic,380-32);
                ldc_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,ldc_boundary,ldc->bytes+0x10000);
            }
            pblm=fp_bank("im-aux-28",0x17280000,0x10000);
            if (sensor_regs) pblm_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,pblm_done,NULL);
            fp_bank("im-table",0x16640000,0x60000);
            if (sensor_regs) {
                // Corresponding image LUT banks, located from 1002 pointer
                // literals and byte-copy loop 0xa3c30. No processing implied.
                add_ram("im-pro-tables",0x16800000,0x200000);
                add_ram("im-aux-tables",0x16a00000,0x100000);
                add_ram("im-control-tables",0x16b00000,0x100000);
            }
        }
        fp_bank("system-aux",0xd156000,0x1000);
        if (getenv("FP2_SLOTS")) {
            fp_bank("spi0",0xf000000,0x1000);
            fp_bank("spi1",0xf001000,0x1000);
            fp_bank("spi2",0xf002000,0x1000);
            fp_bank("spi3",0xdd00000,0x1000);
        }
        if (getenv("FP2_SLOTS")) {
            audio_input=fp_bank("audio-config",0xe200000,0x10000);
            FP2Bank *dma=fp_bank("peri-dma",0xe100000,0x40000);
            if (getenv("FP2_PIPE")) {
                audio_dmac=dma;
                for (unsigned i=0;i<4;i++) {
                    audio_irq[i]=qdev_get_gpio_in(ic,315+i-32);
                    audio_timer[i]=timer_new_ns(QEMU_CLOCK_VIRTUAL,audio_tick,GUINT_TO_POINTER(i));
                }
            }
        }
        FP2Bank *adc=fp_bank("pmc-5",0xdff5000,0x1000);
        if (getenv("FP2_INPUTS")) {
            pmc_adc=adc;
            key_seq=getenv("FP2_KEYS");
            if (getenv("FP2_LIVE")) {
                af_trace_init();
                key_fd=open("input",O_RDONLY|O_NOFOLLOW);
                if (key_fd<0) exit(2);
                ack_fd=open("studio.ack",O_WRONLY|O_NOFOLLOW);
                half_fd=open("shutter.half",O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
            }
            if (key_fd>=0 || (key_seq && *key_seq)) {
                key_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,key_event,NULL);
                if (ack_fd<0) timer_mod(key_timer,8000000000LL);
            }
            adc->irq=qdev_get_gpio_in(ic,394-32);
            adc_done=timer_new_ns(QEMU_CLOCK_VIRTUAL,adc_sample,NULL);
        }
        fp_bank("pmc-timer",0xdff6000,0x1000);
        if (getenv("FP2_SLOTS")) {
            fp_bank("xm6-control",0x1cc00000,0x1000);
            fp_bank("xm6-peripheral",0x1d000000,0xcc);
            fp_bank("xm6-mailbox",0x1d001000,0x904);
            FP2Bank *cnn=fp_bank("cnn-config",0x1d040000,0x1000);
            if (getenv("FP2_LIVE") && getenv("FP2_MT")) vip_init(ic,cnn);
            FP2Bank *tl4=fp_bank("tl4-control",0xdf80000,0x1000);
            // 1002 +0x262ff4 requires an idle core before the IMU task
            // loads TL4 code/data (+0x263098, +0x2630b8). No DSP execution
            // or simulated boot acknowledgement. Round each range to 4 KiB.
            stl_le_p(tl4->bytes+4,1);
            add_ram("tl4-code",0x1e000000,0x10000);
            add_ram("tl4-data",0x1e200000,0x12000);
            add_ram("xm6-memory",0x1c000000,0x80000);
            add_ram("xm6-workspace",0x1c200000,0x10000);
        }
        if (getenv("FP2_IMAGING")) {
            FP2Bank *jpeg=fp_bank("jpeg",0x16e20000,0x10000);
            if (panel_ddr && getenv("FP2_LIVE")) {
                jpeg->irq=qdev_get_gpio_in(ic,152-32);
                jpeg_timer=timer_new_ns(QEMU_CLOCK_VIRTUAL,jpeg_done,jpeg);
            }
        }
        if (getenv("FP2_SLOTS")) {
            fp_bank("exiu",0xc86f000,0x1000);
            fp_bank("xdmac0",0xc840000,0x1000);
            fp_bank("xdmac1",0xc850000,0x1000);
            if (getenv("FP2_MAIL")) {
                create_mailboxes(ic);
            } else {
                fp_bank("ipcu0",0xc851000,0x1000);
                fp_bank("ipcu1",0xc852000,0x1000);
                fp_bank("ipcu2",0xc853000,0x1000);
            }
        }
        fp_bank("pmc-a",0xdffa000,0x1000);
        fp_bank("ccu-extra",0xd155000,0x1000);
        fp_bank("noc-range",0x14000000,0x200000);
        fp_bank("noc-bar02",0x14c0a000,0x80);
        fp_bank("noc-bar11",0x14c0d000,0x80);
        fp_bank("noc-bar12",0x14c0e000,0x80);
    }
}
