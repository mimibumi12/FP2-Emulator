// SPDX-License-Identifier: GPL-2.0-or-later
// 1002 still PRE0. +0xa51f0/+0xa5510 are the SRO lane/top handlers,
// +0xa5ab0/+0xa5cc0 the B2B equivalents. No guest event flags written.
// 0.9 ms latency is an estimate. This models completion, not raw optics.
static qemu_irq pg_top[2],pg_data[2];
static QEMUTimer *pg_launch[2];
static void pg_update(unsigned b,bool kick) {
    uint8_t *r=b?b2r_bank->bytes:sensor_regs->bytes+0x100000;
    uint8_t *en=r+(b?0x20:0x2c);
    unsigned mask=ldl_le_p(en)&0x11;
    if(kick)stl_le_p(en+4,ldl_le_p(en+4)|(mask&1));
    qemu_set_irq(pg_top[b],(mask&ldl_le_p(en+4))!=0);
    unsigned pending=0;
    for(unsigned k=0;k<(b?9:14);k++){
        unsigned ptr=b ? (k<5?0x3600+256*k:0x2a00+256*(k-5)) :
                         (k<2?0x1100+2048*k:k<12?0x4800+256*(k-2):0x3e00+256*(k-12));
        unsigned delta=b?(k<5?16:28):(k<2?12:k<12?16:28);
        uint8_t *a=r+ptr+delta;
        unsigned armed=ldl_le_p(a)&1;
        if(kick && armed && (ldl_le_p(r+ptr-(delta==12?256:0))&3)==1) {
            stl_le_p(a+4,ldl_le_p(a+4)|1);

        }
        pending|=armed&ldl_le_p(a+4);
    }
    qemu_set_irq(pg_data[b],pending!=0);

}
static void pg_tick(void *opaque){pg_update(GPOINTER_TO_UINT(opaque),true);}
static bool pg_write(unsigned pipe,unsigned offset,unsigned value){
    uint8_t *r=pipe?b2r_bank->bytes:sensor_regs->bytes+0x100000;
    bool top=offset==(pipe?0x24:0x30);
    bool lane=pipe ? ((offset>=0x3600&&offset<0x3b00&&(offset&255)==20)||(offset>=0x2a00&&offset<0x2e00&&(offset&255)==32)):
                    (offset==0x1110||offset==0x1910||(offset>=0x4800&&offset<0x5200&&(offset&255)==20)||(offset>=0x3e00&&offset<0x4000&&(offset&255)==32));
    if(lane||top){
        stl_le_p(r+offset,ldl_le_p(r+offset)&~value);
        pg_update(pipe,false);
        return true;
    }
    if(offset==4 && (value&1) && (ldl_le_p(r+(pipe?32:44))&1))
        timer_mod(pg_launch[pipe],qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+900000);
    return false;
}
static void pg_init(DeviceState *ic){
    for(unsigned i=0;i<2;i++){
        pg_top[i]=qdev_get_gpio_in(ic,188+6*i-32);
        pg_data[i]=qdev_get_gpio_in(ic,187+6*i-32);
        pg_launch[i]=timer_new_ns(QEMU_CLOCK_VIRTUAL,pg_tick,GUINT_TO_POINTER(i));
    }
}
