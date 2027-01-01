// SPDX-License-Identifier: GPL-2.0-or-later
// Included only by the private macOS native board's qemu-timer.c.
#include <sys/select.h>
#include "qemu/seqlock.h"

// MTTCG advances virtual time at wall speed even if an interrupt handler
// is descheduled. During high-speed readout, budget more host execution
// time for the entire SoC, not just the sensor or a particular interrupt.
// The device callbacks changing the slope run under the BQL. Clock readers
// also include vCPU threads sampling the ARM generic timer without the BQL.
static QemuSeqLock fp2_clock_lock;
static int64_t fp2_real_epoch, fp2_guest_epoch;
static unsigned fp2_divisor = 1;

static int64_t fp2_virtual_clock(void)
{
    unsigned seq;
    int64_t now;
    do {
        seq = seqlock_read_begin(&fp2_clock_lock);
        int64_t elapsed = cpus_get_virtual_clock() - qatomic_read(&fp2_real_epoch);
        now = qatomic_read(&fp2_guest_epoch) + elapsed / qatomic_read(&fp2_divisor);
    } while (seqlock_read_retry(&fp2_clock_lock, seq));
    return now;
}

void fp2_clock_divide(unsigned divisor);
void fp2_clock_divide(unsigned divisor)
{
    if (divisor == fp2_divisor) {
        return;
    }
    seqlock_write_begin(&fp2_clock_lock);
    int64_t host = cpus_get_virtual_clock();
    int64_t guest = fp2_guest_epoch + (host - fp2_real_epoch) / fp2_divisor;
    qatomic_set(&fp2_real_epoch, host);
    qatomic_set(&fp2_guest_epoch, guest);
    qatomic_set(&fp2_divisor, divisor);
    seqlock_write_end(&fp2_clock_lock);
}

static int fp2_poll_ns(GPollFD *fds, guint nfds, int64_t timeout)
{
    if (timeout <= 0 || timeout >= 1000000 || !getenv("FP2_LIVE")) {
        return g_poll(fds, nfds, qemu_timeout_ns_to_ms(timeout));
    }

    // Keep GLib in charge of revents, including duplicates, HUP and
    // NVAL. pselect supplies just the interruptible sub-ms sleep.
    int ready = g_poll(fds, nfds, 0);
    if (ready != 0) {
        return ready;
    }
    fd_set readfds, writefds, exceptfds;
    FD_ZERO(&readfds);
    FD_ZERO(&writefds);
    FD_ZERO(&exceptfds);
    int maxfd = -1;
    for (guint i = 0; i < nfds; i++) {
        int fd = fds[i].fd;
        unsigned events = fds[i].events;
        if (fd < 0) {
            continue;
        }
        if (fd >= FD_SETSIZE || !(events & (G_IO_IN | G_IO_OUT | G_IO_PRI))) {
            // Do not truncate a poll set that select cannot represent.
            return g_poll(fds, nfds, qemu_timeout_ns_to_ms(timeout));
        }
        if (events & G_IO_IN) FD_SET(fd, &readfds);
        if (events & G_IO_OUT) FD_SET(fd, &writefds);
        if (events & G_IO_PRI) FD_SET(fd, &exceptfds);
        maxfd = MAX(maxfd, fd);
    }

    // Darwin may truncate sub-microsecond waits. Round up, never spin.
    struct timespec delay = { .tv_nsec = ((timeout + 999) / 1000) * 1000 };
    if (pselect(maxfd + 1, &readfds, &writefds, &exceptfds, &delay, NULL) < 0) {
        if (errno == EINTR) {
            return -1;
        }
        return g_poll(fds, nfds, qemu_timeout_ns_to_ms(timeout));
    }
    return g_poll(fds, nfds, 0);
}
