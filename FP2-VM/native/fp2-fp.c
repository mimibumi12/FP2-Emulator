// GPL-2.0-or-later. Floating-point unit state left by original EL3 startup.
#include "qemu/osdep.h"
#include "target/arm/cpu.h"
#include "system/reset.h"
#include "system/system.h"
extern void fp2_irq_handoff(void);
static void fp2_reset(void *opaque){
    fp2_irq_handoff();
    CPUState *core;
    CPU_FOREACH(core) {
        CPUARMState *state=&ARM_CPU(core)->env;
        state->cp15.cpacr_el1=0x300000;
        if (core->cpu_index==3 && getenv("FP2_LINUX")) {
            state->xregs[0]=0x4e1000000ULL;
        }
        arm_rebuild_hflags(state);
    }
}
static void fp2_ready(Notifier *n,void *data){
    qemu_register_reset(fp2_reset,NULL);
}
void fp2_model_fp(void);
void fp2_model_fp(void){
    static Notifier notice={.notify=fp2_ready};
    qemu_add_machine_init_done_notifier(&notice);
}
