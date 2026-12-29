// SPDX-License-Identifier: GPL-2.0-or-later
// Studio's LS032B3SX panel. 1002 +0x2ed240 polls +0x2bfc70, selecting
// register 2 on I2C0 / 0x38, then reading the count and first contact.
// +0x2bfd58 decodes event[7:6], ID[7:4] and two 12-bit coordinates.
// One sample per poll preserves even a press/release between two frames.
static struct {
    uint8_t fifo[5], remaining;
    bool selected, down;
    uint16_t x,y;
    off_t cursor;
} touch_panel;

static bool touch_transfer(uint8_t *regs)
{
    static int fd=-1;
    if (ack_fd<0 || ldl_le_p(regs+8)!=0x38) return false;
    if (!(ldl_le_p(regs)&1)) {
        touch_panel.selected=(ldl_le_p(regs+0xc)==2);
        return touch_panel.selected;
    }
    if (!touch_panel.selected || ldl_le_p(regs+0x14)!=5) return false;
    touch_panel.selected=false;
    if (fd<0) fd=open("touch",O_RDONLY|O_CREAT|O_NOFOLLOW|O_NONBLOCK,0600);
    uint8_t sample[4];
    bool held=touch_panel.down;
    if (fd>=0 && pread(fd,sample,4,touch_panel.cursor)==4) {
        touch_panel.cursor+=4;
        unsigned x=lduw_le_p(sample), y=lduw_le_p(sample+2);
        touch_panel.down=x<1024 && y<682; // 0xffff,0xffff lifts the finger
        if (touch_panel.down) {
            touch_panel.x=x;
            touch_panel.y=682-y; // 1002 +0x2bfdc8 subtracts Y from 0x2aa
        }
    }
    unsigned event=!touch_panel.down ? 1 : held ? 2 : 0;
    touch_panel.fifo[0]=touch_panel.down;
    touch_panel.fifo[1]=(event<<6)|(touch_panel.x>>8);
    touch_panel.fifo[2]=touch_panel.x;
    touch_panel.fifo[3]=touch_panel.y>>8; // single finger, ID 0
    touch_panel.fifo[4]=touch_panel.y;
    touch_panel.remaining=5;
    stl_le_p(regs+0x14,0); // all five bytes now in the RX FIFO
    return true;
}
