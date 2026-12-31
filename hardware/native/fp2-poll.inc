// SPDX-License-Identifier: GPL-2.0-or-later
// Included only by the private macOS native board's qemu-timer.c.
#include <sys/select.h>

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
