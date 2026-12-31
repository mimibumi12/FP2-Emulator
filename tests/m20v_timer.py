"""Run the board timer against PREVD and lens reloads without a QEMU build."""
from pathlib import Path
import subprocess
import tempfile


NATIVE = Path(__file__).resolve().parents[1] / "hardware/native"
PROBE = r"""
#include <assert.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>

typedef uint64_t hwaddr;
typedef int QEMUTimer, qemu_irq, DeviceState;
typedef struct {
    uint64_t (*read)(void *, hwaddr, unsigned);
    void (*write)(void *, hwaddr, uint64_t, unsigned);
    int endianness;
} MemoryRegionOps;
#define DEVICE_LITTLE_ENDIAN 0
#define qemu_irq_raise(x) ((void)0)
#define qemu_irq_lower(x) ((void)0)
#define qdev_get_gpio_in(ic,i) (i)
#define timer_new_ns(clock,cb,arg) NULL
#define timer_del(timer) (deadline=0)
#define timer_mod(timer,t) (deadline=(t))
#define missing(...) abort()
#define qemu_clock_get_ns(clock) now
static uint64_t now, deadline;
static uint32_t selector;
static uint64_t ccu_read(void *opaque, hwaddr offset, unsigned size)
{
    assert(offset==0x24 && size==4);
    return selector<<28;
}
#include "m20v-timer.inc"

static void verify(unsigned ch, unsigned csl, uint32_t count, uint64_t ns)
{
    unsigned off=ch*16;
    now=4200;
    static QEMUTimer timer;
    channel[ch].event=&timer;
    timerops.write(NULL,off+8,count-1,4);
    // +38c1ec, +38bc8c and +2281b0 use +dc960 in one-shot mode.
    bool one_shot=ch==3 || ch==13 || ch==14;
    timerops.write(NULL,off,(one_shot ? 0xb : 0x1b)|(csl<<10),4);
    assert(deadline==now+ns);
    assert(vd_oneshot_active()==(one_shot && ns<8200000));
    assert(timerops.read(NULL,off+4,4)==count-1);
    now=deadline-1;
    assert(timerops.read(NULL,off+4,4)==0);
    assert(!(timerops.read(NULL,off,4)&4));
    now=deadline;
    deadline=0;
    tick(channel+ch);
    assert(timerops.read(NULL,off,4)&4);
    // An expired timer still holds its line high until the ISR clears it.
    assert(vd_oneshot_active()==(one_shot && ns<8200000));
    assert(deadline==(one_shot ? 0 : now+ns));
    timerops.write(NULL,off,0,4);
    assert(!deadline && !vd_oneshot_active());
}

int main(void)
{
    // 1002 +dbee0 accepts microseconds, picks the largest exact divisor.
    verify(3,0,31333*27,31333000);
    verify(3,0,6333*27,6333000);
    verify(3,1,6750,1000000);
    verify(3,2,2700,1600000);
    // Recorded 60 Hz TMRLR values, then +227fe0 ADV with no offset
    // at 120 Hz. Both lens timers must expire before the next SG edge.
    verify(13,0,0x654a1+1,15366000);
    verify(14,0,0x47a05+1,10866000);
    verify(13,0,(8333-1300)*27,7033000);
    verify(14,0,(8333-4300)*27,4033000);
    for (selector=0;selector<4;selector++) {
        for (unsigned ch=0;ch<20;ch++) {
            if (ch==3 || ch==13 || ch==14) {
                verify(ch,0,27000,1000000*(selector+1));
            } else {
                for (unsigned csl=0;csl<4;csl++)
                    verify(ch,csl,13500,1000000<<csl);
            }
        }
    }
    return 0;
}
"""


def test_prevd():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "hw").mkdir()
        (root / "hw/irq.h").touch()
        program = root / "timer"
        subprocess.run(["cc", "-I", root, "-I", NATIVE, "-x", "c", "-", "-o", program],
                       input=PROBE, text=True, check=True, cwd=root)
        subprocess.run([program], check=True, cwd=root)


if __name__ == "__main__":
    test_prevd()
